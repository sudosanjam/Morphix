"""Unit tests for HistoryService path sanitization, WAL mode, limit cap, and pruning."""

import time
from pathlib import Path
from app.core.jobs import JobItem, JobState
from app.services.history import HistoryService


def test_history_stores_filenames_only(tmp_path):
    db_path = tmp_path / "history.db"
    svc = HistoryService(db_path=db_path)
    job = JobItem(
        id="job-1",
        source_path="/secret/user/dir/photo.png",
        target_path="/secret/user/out/photo.webp",
        target_format="webp",
        engine="images",
        status=JobState.COMPLETED,
    )
    svc.record_job(job)
    entries = svc.list_history()
    assert len(entries) == 1
    assert entries[0]["source_name"] == "photo.png"
    assert entries[0]["target_name"] == "photo.webp"
    assert "source_path" not in entries[0]
    assert "target_path" not in entries[0]


def test_history_wal_mode_and_prune(tmp_path):
    db_path = tmp_path / "history_wal.db"
    svc = HistoryService(db_path=db_path)
    conn = svc._get_conn()
    try:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode.lower() == "wal"
    finally:
        conn.close()

    old_job = JobItem(
        id="old-1",
        source_path="old.png",
        target_format="webp",
        status=JobState.COMPLETED,
        created_at=time.time() - (40 * 86400),
    )
    new_job = JobItem(
        id="new-1",
        source_path="new.png",
        target_format="webp",
        status=JobState.COMPLETED,
        created_at=time.time(),
    )
    svc.record_job(old_job)
    svc.record_job(new_job)

    deleted = svc.prune_history(days=30)
    assert deleted == 1
    remaining = svc.list_history(limit=9999)
    assert len(remaining) == 1
    assert remaining[0]["id"] == "new-1"
