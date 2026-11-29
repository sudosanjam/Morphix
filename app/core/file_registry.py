"""Per-process filesystem authorization and opaque file ID registry."""

import os
import stat
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from app.core.errors import SecurityError


@dataclass(frozen=True)
class RegisteredFile:
    """Metadata for a registered file in the current process."""

    file_id: str
    path: Path
    display_name: str


class FileRegistry:
    """Thread-safe, in-memory registry mapping opaque file IDs to authorized Paths."""

    def __init__(self) -> None:
        self._entries: Dict[str, RegisteredFile] = {}
        self._lock = threading.Lock()

    def register(self, real_path: Path, display_name: Optional[str] = None) -> str:
        """Store a canonicalized path and return an opaque UUID hex file_id."""
        resolved = Path(real_path).resolve()
        file_id = uuid.uuid4().hex
        name = display_name or resolved.name
        entry = RegisteredFile(file_id=file_id, path=resolved, display_name=name)
        with self._lock:
            self._entries[file_id] = entry
        return file_id

    def resolve(self, file_id: str) -> Path:
        """Return the authorized Path for file_id or raise SecurityError."""
        if not file_id or not isinstance(file_id, str):
            raise SecurityError("Invalid file identifier.")
        with self._lock:
            entry = self._entries.get(file_id)
        if entry is None:
            raise SecurityError("Unknown or expired file identifier.")
        return entry.path

    def get_display_name(self, file_id: str) -> str:
        """Return the display filename for a registered file_id."""
        with self._lock:
            entry = self._entries.get(file_id)
        if entry is None:
            raise SecurityError("Unknown or expired file identifier.")
        return entry.display_name

    def remove(self, file_id: str) -> None:
        """Remove a file_id from the registry."""
        with self._lock:
            self._entries.pop(file_id, None)

    def clear(self) -> None:
        """Clear all entries (useful for testing)."""
        with self._lock:
            self._entries.clear()

    def canonical_and_check(self, path: Path, allowed_roots: List[Path]) -> Path:
        """
        Resolve symlinks/junctions, canonicalize, and verify the result is
        under one of allowed_roots. Raises SecurityError on traversal or escape.
        """
        if not allowed_roots:
            raise SecurityError("No allowed root directories configured.")

        raw_str = str(path)
        if "\x00" in raw_str:
            raise SecurityError("Null byte in path.")

        try:
            resolved = Path(path).resolve(strict=False)
        except OSError as exc:
            raise SecurityError(f"Invalid path: {exc}") from exc

        # Reject device/special files if the path exists
        if resolved.exists():
            try:
                st = resolved.stat()
                if stat.S_ISCHR(st.st_mode) or stat.S_ISBLK(st.st_mode) or stat.S_ISFIFO(st.st_mode) or stat.S_ISSOCK(st.st_mode):
                    raise SecurityError("Special or device files are not allowed.")
            except OSError as exc:
                raise SecurityError(f"Cannot inspect path: {exc}") from exc

        # Check against each allowed root
        for root in allowed_roots:
            try:
                resolved_root = Path(root).resolve(strict=False)
                resolved.relative_to(resolved_root)
                return resolved
            except ValueError:
                continue

        raise SecurityError("Path is outside authorized directories.")


file_registry = FileRegistry()
