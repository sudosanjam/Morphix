"""SQLite-backed persistent conversion history."""

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
from pydantic import BaseModel

from app.config import config
from app.core.jobs import JobItem, JobState, jobs


class HistoryEntry(BaseModel):
    id: str
    source_name: str
    target_name: Optional[str] = None
    source_format: str
    target_format: str
    engine: Optional[str] = None
    status: str
    settings: Dict[str, Any] = {}
    source_size_bytes: Optional[int] = None
    output_size_bytes: Optional[int] = None
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    created_at: float


class HistoryService:
    """Manages SQLite storage for conversion history."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or config.history_db
        self._write_lock = threading.Lock()
        self._init_db()
        # Connect to job manager callback
        jobs.register_completion_callback(self.record_job)

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def _init_db(self):
        with self._write_lock:
            conn = self._get_conn()
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS history (
                        id TEXT PRIMARY KEY,
                        source_name TEXT NOT NULL,
                        target_name TEXT,
                        source_format TEXT NOT NULL,
                        target_format TEXT NOT NULL,
                        engine TEXT,
                        status TEXT NOT NULL,
                        settings_json TEXT,
                        source_size_bytes INTEGER,
                        output_size_bytes INTEGER,
                        duration_seconds REAL,
                        error_message TEXT,
                        created_at REAL NOT NULL
                    )
                """)
                # Migrate legacy columns if upgrading from pre-Phase 3 DB
                cols = {r["name"] for r in conn.execute("PRAGMA table_info(history)").fetchall()}
                if "source_path" in cols and "source_name" not in cols:
                    conn.execute("ALTER TABLE history RENAME COLUMN source_path TO source_name")
                if "target_path" in cols and "target_name" not in cols:
                    conn.execute("ALTER TABLE history RENAME COLUMN target_path TO target_name")
                conn.commit()
            finally:
                conn.close()

    def record_job(self, job: JobItem):
        """Save completed or failed job record (filename-only, no full paths)."""
        src_name = Path(job.source_path).name if job.source_path else "unknown"
        tgt_name = Path(job.target_path).name if job.target_path else None
        src_ext = Path(job.source_path).suffix.lower().lstrip(".") or "unknown"
        with self._write_lock:
            conn = self._get_conn()
            try:
                conn.execute("""
                    INSERT OR REPLACE INTO history (
                        id, source_name, target_name, source_format, target_format,
                        engine, status, settings_json, source_size_bytes,
                        output_size_bytes, duration_seconds, error_message, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    job.id,
                    src_name,
                    tgt_name,
                    src_ext,
                    job.target_format,
                    job.engine,
                    job.status,
                    json.dumps(job.settings),
                    job.source_size_bytes,
                    job.output_size_bytes,
                    job.duration_seconds,
                    job.error_message,
                    job.created_at
                ))
                conn.commit()
            finally:
                conn.close()

    def list_history(
        self,
        limit: int = 100,
        offset: int = 0,
        status: Optional[str] = None,
        search: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List conversion history entries with optional filtering."""
        limit = max(1, min(limit, 1000))
        offset = max(0, offset)

        query = "SELECT * FROM history"
        params: List[Any] = []
        conditions = []

        if status:
            conditions.append("status = ?")
            params.append(status)

        if search:
            conditions.append("(source_name LIKE ? OR target_name LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        conn = self._get_conn()
        try:
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()
            results = []
            for r in rows:
                settings = {}
                if r["settings_json"]:
                    try:
                        settings = json.loads(r["settings_json"])
                    except Exception:
                        pass
                results.append({
                    "id": r["id"],
                    "source_name": r["source_name"],
                    "target_name": r["target_name"],
                    "source_format": r["source_format"],
                    "target_format": r["target_format"],
                    "engine": r["engine"],
                    "status": r["status"],
                    "settings": settings,
                    "source_size_bytes": r["source_size_bytes"],
                    "output_size_bytes": r["output_size_bytes"],
                    "duration_seconds": r["duration_seconds"],
                    "error_message": r["error_message"],
                    "created_at": r["created_at"],
                })
            return results
        finally:
            conn.close()

    def clear_history(self) -> int:
        with self._write_lock:
            conn = self._get_conn()
            try:
                cur = conn.execute("DELETE FROM history")
                conn.commit()
                return cur.rowcount
            finally:
                conn.close()

    def delete_entry(self, entry_id: str) -> bool:
        with self._write_lock:
            conn = self._get_conn()
            try:
                cur = conn.execute("DELETE FROM history WHERE id = ?", (entry_id,))
                conn.commit()
                return cur.rowcount > 0
            finally:
                conn.close()

    def prune_history(self, days: int = 30) -> int:
        """Delete terminal history entries older than `days` days."""
        cutoff = time.time() - (days * 86400)
        with self._write_lock:
            conn = self._get_conn()
            try:
                cur = conn.execute(
                    "DELETE FROM history WHERE created_at < ? AND status IN ('completed', 'failed', 'cancelled')",
                    (cutoff,)
                )
                conn.commit()
                return cur.rowcount
            finally:
                conn.close()


# Singleton history service instance
history = HistoryService()
