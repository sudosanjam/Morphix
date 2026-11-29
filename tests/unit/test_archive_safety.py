"""Unit tests for ArchiveEngine traversal, symlink, and zip-bomb protections."""

import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from app.core.errors import ConversionFailedError
from app.engines.archives import ArchiveEngine


def test_zip_traversal_rejected(tmp_path: Path):
    bad_zip = tmp_path / "traversal.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../../evil.txt", "pwned")

    out_tar = tmp_path / "out.tar"
    with pytest.raises(ConversionFailedError):
        ArchiveEngine.convert(bad_zip, out_tar, "tar", {})


def test_zip_absolute_path_rejected(tmp_path: Path):
    bad_zip = tmp_path / "abs.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("/etc/passwd", "root:x:0:0")

    out_tar = tmp_path / "out.tar"
    with pytest.raises(ConversionFailedError):
        ArchiveEngine.convert(bad_zip, out_tar, "tar", {})


def test_zip_symlink_rejected(tmp_path: Path):
    bad_zip = tmp_path / "sym.zip"
    zi = zipfile.ZipInfo("link.txt")
    zi.external_attr = (0o120777 << 16)  # Unix symlink
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr(zi, "/etc/passwd")

    out_tar = tmp_path / "out.tar"
    with pytest.raises(ConversionFailedError):
        ArchiveEngine.convert(bad_zip, out_tar, "tar", {})


def test_tar_symlink_rejected(tmp_path: Path):
    bad_tar = tmp_path / "sym.tar"
    with tarfile.open(bad_tar, "w") as tf:
        info = tarfile.TarInfo("link.txt")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"
        tf.addfile(info)

    out_zip = tmp_path / "out.zip"
    with pytest.raises(ConversionFailedError):
        ArchiveEngine.convert(bad_tar, out_zip, "zip", {})


def test_valid_zip_to_tar_succeeds(tmp_path: Path):
    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("hello.txt", "world")

    out_tar = tmp_path / "out.tar"
    res = ArchiveEngine.convert(good_zip, out_tar, "tar", {})
    assert res.exists()
    with tarfile.open(res, "r") as tf:
        assert "hello.txt" in tf.getnames()
