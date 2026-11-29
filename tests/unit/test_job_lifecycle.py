"""Unit tests for JobManager state machine, bounded queue, cancellation, and retention."""

import time
import pytest
from app.core.jobs import JobManager, JobItem, JobState
from app.core.errors import OverloadError


def test_state_transition_guard():
    jm = JobManager(max_workers=1)
    try:
        job = JobItem(source_path="a.png", target_format="webp")
        assert job.status == JobState.PENDING
        assert jm._transition_state(job, JobState.PREPARING) is True
        assert jm._transition_state(job, JobState.RUNNING) is True
        assert jm._transition_state(job, JobState.VALIDATING) is True
        assert jm._transition_state(job, JobState.COMPLETED) is True
        # Terminal state cannot transition backwards
        assert jm._transition_state(job, JobState.RUNNING) is False
        assert jm._transition_state(job, JobState.CANCELLED) is False
        assert job.status == JobState.COMPLETED
    finally:
        jm.shutdown(wait=False)


def test_clear_finished_keeps_validating():
    jm = JobManager(max_workers=1)
    try:
        j_val = JobItem(id="val", source_path="a.png", target_format="webp", status=JobState.VALIDATING)
        j_done = JobItem(id="done", source_path="b.png", target_format="webp", status=JobState.COMPLETED)
        jm._jobs = {"val": j_val, "done": j_done}
        jm.clear_finished()
        assert "val" in jm._jobs
        assert "done" not in jm._jobs
    finally:
        jm.shutdown(wait=False)


def test_bounded_queue_overload_and_shutdown():
    jm = JobManager(max_workers=1, max_queued=1)
    try:
        assert jm._submission_gate.acquire(blocking=False) is True
        with pytest.raises(OverloadError):
            jm.submit_job("nonexistent.png", "webp")
        jm._submission_gate.release()
    finally:
        jm.shutdown(wait=False)

    with pytest.raises(OverloadError):
        jm.submit_job("nonexistent.png", "webp")


def test_prune_jobs_removes_expired_terminal():
    jm = JobManager(max_workers=1)
    try:
        old_job = JobItem(
            id="old",
            source_path="a.png",
            target_format="webp",
            status=JobState.COMPLETED,
            created_at=time.time() - 7200,
        )
        fresh_job = JobItem(
            id="fresh",
            source_path="b.png",
            target_format="webp",
            status=JobState.COMPLETED,
            created_at=time.time(),
        )
        jm._jobs = {"old": old_job, "fresh": fresh_job}
        jm._prune_jobs()
        assert "old" not in jm._jobs
        assert "fresh" in jm._jobs
    finally:
        jm.shutdown(wait=False)
