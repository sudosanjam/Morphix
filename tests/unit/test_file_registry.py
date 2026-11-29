"""Unit tests for app.core.file_registry."""

import os
import sys
from pathlib import Path

import pytest

from app.core.errors import SecurityError
from app.core.file_registry import FileRegistry


def test_register_returns_uuid_hex(tmp_path: Path):
    reg = FileRegistry()
    f = tmp_path / "sample.txt"
    f.write_text("hello")
    fid = reg.register(f, "sample.txt")
    assert isinstance(fid, str)
    assert len(fid) == 32
    int(fid, 16)  # valid hex


def test_resolve_returns_correct_path(tmp_path: Path):
    reg = FileRegistry()
    f = tmp_path / "doc.pdf"
    f.write_bytes(b"%PDF-1.4")
    fid = reg.register(f, "doc.pdf")
    assert reg.resolve(fid) == f.resolve()
    assert reg.get_display_name(fid) == "doc.pdf"


def test_resolve_unknown_id_raises_security_error():
    reg = FileRegistry()
    with pytest.raises(SecurityError):
        reg.resolve("00000000000000000000000000000000")
    with pytest.raises(SecurityError):
        reg.resolve("")


def test_canonical_and_check_traversal_rejected(tmp_path: Path):
    reg = FileRegistry()
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")

    traversal = allowed / ".." / "outside.txt"
    with pytest.raises(SecurityError):
        reg.canonical_and_check(traversal, [allowed])


def test_canonical_and_check_outside_root_rejected(tmp_path: Path):
    reg = FileRegistry()
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "other" / "file.txt"
    outside.parent.mkdir()
    outside.write_text("data")

    with pytest.raises(SecurityError):
        reg.canonical_and_check(outside, [allowed])


def test_canonical_and_check_symlink_escape_rejected(tmp_path: Path):
    reg = FileRegistry()
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret")

    link = allowed / "escape.txt"
    try:
        os.symlink(outside, link)
    except OSError:
        pytest.skip("Symlink creation requires elevated privileges on this Windows host")

    with pytest.raises(SecurityError):
        reg.canonical_and_check(link, [allowed])


def test_canonical_and_check_valid_path_passes(tmp_path: Path):
    reg = FileRegistry()
    allowed = tmp_path / "allowed"
    sub = allowed / "sub"
    sub.mkdir(parents=True)
    target = sub / "ok.txt"
    target.write_text("ok")

    resolved = reg.canonical_and_check(target, [allowed])
    assert resolved == target.resolve()
