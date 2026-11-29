"""Unit tests for app.config validation, atomic save, and safe temp cleanup."""

import os
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.config import AppSettings, ConfigManager


def test_server_port_out_of_range_rejected():
    with pytest.raises(ValidationError):
        AppSettings(server_port=80)
    with pytest.raises(ValidationError):
        AppSettings(server_port=70000)


def test_server_host_non_loopback_rejected():
    with pytest.raises(ValidationError):
        AppSettings(server_host="0.0.0.0")
    with pytest.raises(ValidationError):
        AppSettings(server_host="192.168.1.10")
    assert AppSettings(server_host="localhost").server_host == "localhost"


def test_max_workers_out_of_range_rejected():
    with pytest.raises(ValidationError):
        AppSettings(max_workers=0)
    with pytest.raises(ValidationError):
        AppSettings(max_workers=64)


def test_nonexistent_custom_ffmpeg_handled_gracefully(tmp_path: Path):
    missing = tmp_path / "no_such_ffmpeg.exe"
    settings = AppSettings(custom_ffmpeg_path=str(missing))
    assert settings.custom_ffmpeg_path is None


def test_output_dir_outside_home_rejected(tmp_path: Path):
    outside = Path("C:/Windows/Temp") if os.name == "nt" else Path("/tmp")
    if outside.exists():
        try:
            outside.resolve().relative_to(Path.home().resolve())
            pytest.skip("Test temp dir is inside home")
        except ValueError:
            with pytest.raises(ValidationError):
                AppSettings(default_output_dir=str(outside))


def test_atomic_save_preserves_existing_on_failure(tmp_path: Path):
    cfg = ConfigManager(config_dir=tmp_path / "cfg", data_dir=tmp_path / "data")
    cfg.save_settings(AppSettings(theme="dark"))
    assert cfg.settings_file.exists()

    with patch("os.replace", side_effect=OSError("disk full")):
        with pytest.raises(OSError):
            cfg.save_settings(AppSettings(theme="light"))

    # Original file remains intact and valid JSON
    reloaded = cfg.load_settings()
    assert reloaded.theme == "dark"


def test_clean_temp_files_skips_active_jobs(tmp_path: Path):
    cfg = ConfigManager(config_dir=tmp_path / "cfg", data_dir=tmp_path / "data")
    active_file = cfg.temp_dir / "active.bin"
    stale_file = cfg.temp_dir / "stale.bin"
    active_file.write_bytes(b"123")
    stale_file.write_bytes(b"456")

    # Make both files old enough (> 30 min)
    old_time = time.time() - 3600
    os.utime(active_file, (old_time, old_time))
    os.utime(stale_file, (old_time, old_time))

    from app.core.jobs import JobItem, JobState
    fake_job = JobItem(source_path=str(active_file), target_format="png", status=JobState.RUNNING)

    with patch("app.core.jobs.jobs.list_jobs", return_value=[fake_job]):
        removed = cfg.clean_temp_files(max_age_seconds=1800)

    assert removed == 1
    assert active_file.exists()
    assert not stale_file.exists()
