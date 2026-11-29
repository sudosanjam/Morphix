"""Morphix configuration management and platform-specific path resolution."""

import os
import sys
import json
import time
import shutil
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Set
from pydantic import BaseModel, Field, field_validator

APP_NAME = "Morphix"
VERSION = "1.0.0"


def get_default_config_dir() -> Path:
    """Return platform-appropriate configuration directory."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
        return Path.home() / f".{APP_NAME.lower()}"
    else:
        xdg_config = os.environ.get("XDG_CONFIG_HOME")
        if xdg_config:
            return Path(xdg_config) / APP_NAME.lower()
        return Path.home() / ".config" / APP_NAME.lower()


def get_default_data_dir() -> Path:
    """Return platform-appropriate application data directory."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / APP_NAME
        return get_default_config_dir()
    else:
        xdg_data = os.environ.get("XDG_DATA_HOME")
        if xdg_data:
            return Path(xdg_data) / APP_NAME.lower()
        return Path.home() / ".local" / "share" / APP_NAME.lower()


def get_default_cache_dir() -> Path:
    """Return platform-appropriate cache/temp directory."""
    data_dir = get_default_data_dir()
    return data_dir / "cache"


class AppSettings(BaseModel):
    """User-configurable application settings."""
    theme: str = Field(default="dark", description="'dark' or 'light'")
    default_output_dir: Optional[str] = Field(default=None, description="Default destination folder for converted files")
    overwrite_policy: str = Field(default="rename", description="'rename', 'overwrite', or 'skip'")
    max_workers: int = Field(default_factory=lambda: max(2, min(8, (os.cpu_count() or 4))), description="Concurrency limit")
    history_retention_days: int = Field(default=30, description="Number of days to keep conversion history")
    server_host: str = Field(default="127.0.0.1", description="Local web GUI bind host")
    server_port: int = Field(default=7474, description="Local web GUI port")
    log_level: str = Field(default="INFO", description="Logging level")
    custom_ffmpeg_path: Optional[str] = Field(default=None, description="Custom path to ffmpeg executable")
    custom_pandoc_path: Optional[str] = Field(default=None, description="Custom path to pandoc executable")
    custom_libreoffice_path: Optional[str] = Field(default=None, description="Custom path to soffice executable")

    @field_validator("server_port")
    @classmethod
    def validate_server_port(cls, v: int) -> int:
        if not (1024 <= v <= 65535):
            raise ValueError("server_port must be between 1024 and 65535")
        return v

    @field_validator("server_host")
    @classmethod
    def validate_server_host(cls, v: str) -> str:
        if "\x00" in v or v not in ("127.0.0.1", "localhost"):
            raise ValueError("server_host must be '127.0.0.1' or 'localhost'")
        return v

    @field_validator("max_workers")
    @classmethod
    def validate_max_workers(cls, v: int) -> int:
        if not (1 <= v <= 32):
            raise ValueError("max_workers must be between 1 and 32")
        return v

    @field_validator("history_retention_days")
    @classmethod
    def validate_history_retention_days(cls, v: int) -> int:
        if not (1 <= v <= 3650):
            raise ValueError("history_retention_days must be between 1 and 3650")
        return v

    @field_validator("overwrite_policy")
    @classmethod
    def validate_overwrite_policy(cls, v: str) -> str:
        if "\x00" in v or v not in ("rename", "overwrite", "skip"):
            raise ValueError("overwrite_policy must be 'rename', 'overwrite', or 'skip'")
        return v

    @field_validator("theme")
    @classmethod
    def validate_theme(cls, v: str) -> str:
        if "\x00" in v or v not in ("dark", "light", "system"):
            raise ValueError("theme must be 'dark', 'light', or 'system'")
        return v

    @field_validator("custom_ffmpeg_path", "custom_pandoc_path", "custom_libreoffice_path")
    @classmethod
    def validate_custom_executable(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if "\x00" in v:
            raise ValueError("Executable path contains null byte")
        resolved = Path(v).expanduser().resolve()
        if not resolved.exists() or not resolved.is_file():
            logging.getLogger("morphix").warning(f"Custom executable not found: {resolved.name}")
            return None
        return str(resolved)

    @field_validator("default_output_dir")
    @classmethod
    def validate_default_output_dir(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if "\x00" in v:
            raise ValueError("default_output_dir contains null byte")
        resolved = Path(v).expanduser().resolve()
        if not resolved.exists() or not resolved.is_dir():
            raise ValueError("default_output_dir must be an existing directory")
        home = Path.home().resolve()
        try:
            resolved.relative_to(home)
        except ValueError as exc:
            raise ValueError("default_output_dir must be inside the user's home directory") from exc
        return str(resolved)


class ConfigManager:
    """Manages application paths, settings persistence, and logging."""

    def __init__(self, config_dir: Optional[Path] = None, data_dir: Optional[Path] = None):
        self.config_dir = (config_dir or get_default_config_dir()).resolve()
        self.data_dir = (data_dir or get_default_data_dir()).resolve()
        self.cache_dir = self.data_dir / "cache"
        self.temp_dir = self.data_dir / "temp"
        self.log_dir = self.data_dir / "logs"

        # Ensure essential directories exist
        for d in [self.config_dir, self.data_dir, self.cache_dir, self.temp_dir, self.log_dir]:
            d.mkdir(parents=True, exist_ok=True)

        self.settings_file = self.config_dir / "settings.json"
        self.presets_file = self.config_dir / "presets.json"
        self.history_db = self.data_dir / "history.db"
        self.settings: AppSettings = self.load_settings()

    def load_settings(self) -> AppSettings:
        if self.settings_file.exists():
            try:
                with open(self.settings_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return AppSettings(**data)
            except Exception as e:
                logging.getLogger("morphix").warning(f"Failed to read settings from {self.settings_file.name}: {e}")
        return AppSettings()

    def save_settings(self, settings: AppSettings) -> None:
        self.settings = settings
        tmp_file = self.settings_file.with_suffix(".tmp")
        with open(tmp_file, "w", encoding="utf-8") as f:
            f.write(self.settings.model_dump_json(indent=2))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_file, self.settings_file)

    def update_settings(self, updates: Dict[str, Any]) -> AppSettings:
        curr = self.settings.model_dump()
        curr.update(updates)
        self.settings = AppSettings(**curr)
        self.save_settings(self.settings)
        return self.settings

    def clean_temp_files(self, max_age_seconds: int = 1800) -> int:
        """Clean stale temporary files under temp_dir, preserving active job data."""
        count = 0
        if not self.temp_dir.exists():
            return count

        active_paths: Set[Path] = set()
        try:
            from app.core.jobs import jobs, JobState
            active_states = {JobState.PENDING, JobState.PREPARING, JobState.RUNNING, JobState.VALIDATING}
            for job in jobs.list_jobs():
                if job.status in active_states:
                    if job.source_path:
                        active_paths.add(Path(job.source_path).resolve())
                    if job.target_path:
                        active_paths.add(Path(job.target_path).resolve())
                    for out_f in job.output_files:
                        active_paths.add(Path(out_f).resolve())
        except Exception:
            pass

        now = time.time()
        temp_root = self.temp_dir.resolve()
        for item in temp_root.iterdir():
            try:
                resolved_item = item.resolve()
                resolved_item.relative_to(temp_root)
                if resolved_item in active_paths:
                    continue
                if max_age_seconds > 0 and (now - item.stat().st_mtime) < max_age_seconds:
                    continue
                if item.is_file():
                    item.unlink()
                    count += 1
                elif item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                    count += 1
            except Exception:
                pass
        return count


# Singleton instance
config = ConfigManager()


def setup_logging(log_level: Optional[str] = None) -> logging.Logger:
    """Configure structured local logging."""
    logger = logging.getLogger("morphix")
    level_name = log_level or config.settings.log_level
    numeric_level = getattr(logging, level_name.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    # Avoid duplicate handlers
    if not logger.handlers:
        # File handler
        log_file = config.log_dir / "morphix.log"
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(numeric_level)
        formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s")
        fh.setFormatter(formatter)
        logger.addHandler(fh)

        # Console handler
        ch = logging.StreamHandler(sys.stdout)
        ch.setLevel(numeric_level)
        ch.setFormatter(formatter)
        logger.addHandler(ch)

    return logger
