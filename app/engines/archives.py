"""Archive extraction and packaging: ZIP, TAR, GZ."""

import re
import shutil
import uuid
import zipfile
import tarfile
from pathlib import Path
from typing import Optional, Dict, Any, List

from app.engines.base import EngineCapability
from app.core.errors import ConversionFailedError
from app.core.engine_limits import (
    MAX_ARCHIVE_MEMBERS,
    MAX_ARCHIVE_EXPANDED_BYTES,
    MAX_ARCHIVE_RATIO,
)

_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")


class ArchiveEngine(EngineCapability):
    name = "archives"
    display_name = "Archive Engine (ZIP/TAR/GZ)"

    SUPPORTED_INPUTS = ["zip", "tar", "gz"]
    SUPPORTED_OUTPUTS = ["zip", "tar"]

    @classmethod
    def is_available(cls) -> bool:
        return True

    @classmethod
    def get_version(cls) -> Optional[str]:
        return "python-standard (zipfile & tarfile)"

    @classmethod
    def get_binary_path(cls) -> Optional[str]:
        return "bundled-python"

    @classmethod
    def _validate_member_path(cls, member_name: str, staging_root: Path) -> Path:
        if not member_name or "\x00" in member_name:
            raise ConversionFailedError("Invalid archive member name.")
        if member_name.startswith(("/", "\\")) or _DRIVE_PREFIX_RE.match(member_name):
            raise ConversionFailedError(f"Unsafe absolute or drive path in archive: {member_name}")
        parts = Path(member_name).parts
        if ".." in parts:
            raise ConversionFailedError(f"Path traversal detected in archive: {member_name}")
        resolved_root = staging_root.resolve()
        dest = (resolved_root / member_name).resolve()
        try:
            dest.relative_to(resolved_root)
        except ValueError as exc:
            raise ConversionFailedError(f"Archive member escapes staging directory: {member_name}") from exc
        return dest

    @classmethod
    def _safe_extract_zip(cls, source_path: Path, staging_root: Path) -> None:
        with zipfile.ZipFile(source_path, "r") as zf:
            members = zf.infolist()
            if len(members) > MAX_ARCHIVE_MEMBERS:
                raise ConversionFailedError(f"Archive exceeds maximum member limit ({MAX_ARCHIVE_MEMBERS}).")
            total_expanded = sum(m.file_size for m in members)
            if total_expanded > MAX_ARCHIVE_EXPANDED_BYTES:
                raise ConversionFailedError("Archive expanded size exceeds safety limit.")

            for m in members:
                if (m.external_attr >> 16) & 0xF000 == 0xA000:
                    raise ConversionFailedError(f"Symlink rejected in archive: {m.filename}")
                if m.compress_size > 0 and (m.file_size / m.compress_size) > MAX_ARCHIVE_RATIO:
                    raise ConversionFailedError(f"Suspicious compression ratio in archive: {m.filename}")
                dest = cls._validate_member_path(m.filename, staging_root)
                if m.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(m, "r") as src, open(dest, "wb") as dst:
                        shutil.copyfileobj(src, dst)

    @classmethod
    def _safe_extract_tar(cls, source_path: Path, staging_root: Path, mode: str) -> None:
        with tarfile.open(source_path, mode) as tf:
            members = tf.getmembers()
            if len(members) > MAX_ARCHIVE_MEMBERS:
                raise ConversionFailedError(f"Archive exceeds maximum member limit ({MAX_ARCHIVE_MEMBERS}).")
            total_expanded = sum(m.size for m in members)
            if total_expanded > MAX_ARCHIVE_EXPANDED_BYTES:
                raise ConversionFailedError("Archive expanded size exceeds safety limit.")

            for m in members:
                if m.issym() or m.islnk() or m.isdev() or m.isblk() or m.isfifo():
                    raise ConversionFailedError(f"Unsafe special/link member rejected in archive: {m.name}")
                dest = cls._validate_member_path(m.name, staging_root)
                if m.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                elif m.isfile():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    src = tf.extractfile(m)
                    if src is not None:
                        with src, open(dest, "wb") as dst:
                            shutil.copyfileobj(src, dst)

    @classmethod
    def convert(
        cls,
        source_path: Path,
        target_path: Path,
        target_format: str,
        settings: Dict[str, Any],
        progress_cb=None
    ) -> Path:
        """Convert archive format (e.g. TAR to ZIP or ZIP to TAR)."""
        src_ext = source_path.suffix.lower().lstrip(".")
        tgt_fmt = target_format.lower()
        target_path.parent.mkdir(parents=True, exist_ok=True)

        if progress_cb:
            progress_cb(10, f"Reading archive {source_path.name}...")

        from app.config import config
        temp_extract = config.temp_dir / f"arch_{uuid.uuid4().hex}"
        temp_extract.mkdir(parents=True, exist_ok=True)

        try:
            if src_ext == "zip":
                cls._safe_extract_zip(source_path, temp_extract)
            elif src_ext in ("tar", "gz"):
                mode = "r:gz" if src_ext == "gz" or source_path.name.endswith(".tar.gz") else "r"
                cls._safe_extract_tar(source_path, temp_extract, mode)

            if progress_cb:
                progress_cb(60, f"Compressing into {tgt_fmt.upper()}...")

            if tgt_fmt == "zip":
                with zipfile.ZipFile(target_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for item in temp_extract.rglob("*"):
                        if item.is_file():
                            zf.write(item, item.relative_to(temp_extract))
            elif tgt_fmt == "tar":
                with tarfile.open(target_path, "w") as tf:
                    for item in temp_extract.rglob("*"):
                        if item.is_file():
                            tf.add(item, arcname=str(item.relative_to(temp_extract)))

            if progress_cb:
                progress_cb(100, "Archive conversion complete.")
            return target_path

        except ConversionFailedError:
            raise
        except Exception as e:
            raise ConversionFailedError(f"Archive operation failed: {str(e)}")
        finally:
            shutil.rmtree(temp_extract, ignore_errors=True)
