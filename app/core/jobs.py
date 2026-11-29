"""Job Queue and Concurrency Management."""

import uuid
import time
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable, Set
from pydantic import BaseModel, Field

from app.core.planner import plan_conversion, PlannedJob
from app.core.converter import execute_conversion, ConversionResult
from app.core.errors import JobCancelledError, OverloadError
from app.core.engine_limits import MAX_QUEUED_JOBS, MAX_JOB_RECORDS, JOB_TTL_SECONDS
from app.config import config


class JobState:
    PENDING = "pending"
    PREPARING = "preparing"
    RUNNING = "running"
    VALIDATING = "validating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


_VALID_TRANSITIONS: Dict[str, Set[str]] = {
    JobState.PENDING:    {JobState.PREPARING, JobState.RUNNING, JobState.FAILED, JobState.CANCELLED},
    JobState.PREPARING:  {JobState.RUNNING,   JobState.VALIDATING, JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED},
    JobState.RUNNING:    {JobState.VALIDATING, JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED},
    JobState.VALIDATING: {JobState.COMPLETED,  JobState.FAILED, JobState.CANCELLED},
    JobState.COMPLETED:  set(),
    JobState.FAILED:     set(),
    JobState.CANCELLED:  set(),
}

_TERMINAL_STATES = {JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED}
_ACTIVE_STATES = {JobState.PENDING, JobState.PREPARING, JobState.RUNNING, JobState.VALIDATING}


class JobItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source_path: str
    target_format: str
    target_path: Optional[str] = None
    status: str = JobState.PENDING
    progress: int = 0
    progress_message: str = "Queued"
    engine: Optional[str] = None
    settings: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = Field(default=None)
    created_at: float = Field(default_factory=time.time)
    duration_seconds: Optional[float] = None
    source_size_bytes: Optional[int] = None
    output_size_bytes: Optional[int] = None
    output_files: List[str] = Field(default_factory=list)


class JobManager:
    """Thread-safe background conversion job manager."""

    def __init__(self, max_workers: Optional[int] = None, max_queued: int = MAX_QUEUED_JOBS):
        self.max_workers = max_workers or config.settings.max_workers
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="morphix-worker")
        self._jobs: Dict[str, JobItem] = {}
        self._cancel_flags: Dict[str, bool] = {}
        self._lock = threading.Lock()
        self._on_job_completed_callbacks: List[Callable[[JobItem], None]] = []
        self._submission_gate = threading.BoundedSemaphore(max_queued)
        self._shutting_down = False

    def _transition_state(self, job: JobItem, new_state: str) -> bool:
        """Transition job state under lock if valid. Returns True if transitioned."""
        if job.status == new_state:
            return True
        allowed = _VALID_TRANSITIONS.get(job.status, set())
        if new_state not in allowed:
            return False
        job.status = new_state
        return True

    def register_completion_callback(self, cb: Callable[[JobItem], None]):
        with self._lock:
            self._on_job_completed_callbacks.append(cb)

    def submit_job(
        self,
        source_path: str | Path,
        target_format: str,
        output_destination: Optional[str | Path] = None,
        settings: Optional[Dict[str, Any]] = None,
        overwrite_policy: Optional[str] = None
    ) -> JobItem:
        """Create and queue a new conversion job."""
        if self._shutting_down:
            raise OverloadError("Server is shutting down; not accepting new jobs")
        if not self._submission_gate.acquire(blocking=False):
            raise OverloadError("Job queue is full; try again later")

        job_id = str(uuid.uuid4())
        src_path = str(Path(source_path).resolve())

        job = JobItem(
            id=job_id,
            source_path=src_path,
            target_format=target_format,
            settings=settings or {},
            status=JobState.PENDING,
            progress=0,
            progress_message="Pending..."
        )

        with self._lock:
            self._jobs[job_id] = job
            self._cancel_flags[job_id] = False

        try:
            # Submit to thread pool
            self.executor.submit(
                self._run_job,
                job_id,
                src_path,
                target_format,
                output_destination,
                settings or {},
                overwrite_policy
            )
        except Exception:
            self._submission_gate.release()
            raise

        return job

    def submit_multi_image_pdf_job(
        self,
        image_paths: List[str | Path],
        output_destination: Optional[str | Path] = None,
        settings: Optional[Dict[str, Any]] = None,
        title: Optional[str] = "combined_images"
    ) -> JobItem:
        """Create and queue a multi-image to PDF merge job."""
        if self._shutting_down:
            raise OverloadError("Server is shutting down; not accepting new jobs")
        if not self._submission_gate.acquire(blocking=False):
            raise OverloadError("Job queue is full; try again later")

        job_id = str(uuid.uuid4())
        resolved_paths = [Path(p).resolve() for p in image_paths]

        # Determine output path
        base_name = f"{title or 'combined_images'}.pdf"
        if output_destination:
            dest_p = Path(output_destination).resolve()
            if dest_p.is_dir() or str(output_destination).endswith(("\\", "/")):
                target_file = dest_p / base_name
            else:
                target_file = dest_p
        elif config.settings.default_output_dir:
            dest_p = Path(config.settings.default_output_dir).resolve()
            dest_p.mkdir(parents=True, exist_ok=True)
            target_file = dest_p / base_name
        else:
            target_file = resolved_paths[0].parent / base_name

        # Prevent overwrite by safe rename if file exists
        if target_file.exists():
            counter = 1
            stem = target_file.stem
            while target_file.exists():
                target_file = target_file.parent / f"{stem}_{counter}.pdf"
                counter += 1

        total_bytes = sum(p.stat().st_size for p in resolved_paths if p.exists())

        job = JobItem(
            id=job_id,
            source_path=str(resolved_paths[0]),
            target_format="pdf",
            target_path=str(target_file),
            settings=settings or {},
            status=JobState.PENDING,
            progress=0,
            progress_message="Pending multi-image conversion...",
            engine="pdf",
            source_size_bytes=total_bytes
        )

        with self._lock:
            self._jobs[job_id] = job
            self._cancel_flags[job_id] = False

        self.executor.submit(
            self._run_multi_image_pdf_job,
            job_id,
            resolved_paths,
            target_file,
            settings or {}
        )

        return job

    def cancel_job(self, job_id: str) -> bool:
        """Initiate cooperative cancellation of a pending or running job."""
        with self._lock:
            if job_id not in self._jobs:
                return False
            job = self._jobs[job_id]
            if job.status in _TERMINAL_STATES:
                return False

            self._cancel_flags[job_id] = True
            if job.status == JobState.PENDING:
                self._transition_state(job, JobState.CANCELLED)
                job.progress_message = "Cancelled by user"
            else:
                job.progress_message = "Cancelling..."
            return True

    def get_job(self, job_id: str) -> Optional[JobItem]:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(self) -> List[JobItem]:
        with self._lock:
            return list(self._jobs.values())

    def clear_finished(self):
        with self._lock:
            self._jobs = {
                k: v for k, v in self._jobs.items()
                if v.status in _ACTIVE_STATES
            }

    def _prune_jobs(self):
        """Evict expired or excess terminal job records under lock."""
        now = time.time()
        with self._lock:
            # 1. Remove terminal jobs older than JOB_TTL_SECONDS
            expired = [
                jid for jid, j in self._jobs.items()
                if j.status in _TERMINAL_STATES and (now - j.created_at) > JOB_TTL_SECONDS
            ]
            for jid in expired:
                self._jobs.pop(jid, None)
                self._cancel_flags.pop(jid, None)

            # 2. Enforce MAX_JOB_RECORDS by evicting oldest terminal jobs
            if len(self._jobs) > MAX_JOB_RECORDS:
                terminal = sorted(
                    ((j.created_at, jid) for jid, j in self._jobs.items() if j.status in _TERMINAL_STATES),
                    key=lambda x: x[0]
                )
                excess = len(self._jobs) - MAX_JOB_RECORDS
                for _, jid in terminal[:excess]:
                    self._jobs.pop(jid, None)
                    self._cancel_flags.pop(jid, None)

    def shutdown(self, wait: bool = True, grace_seconds: int = 30):
        """Gracefully stop accepting jobs, cancel pending work, and shut down executor."""
        self._shutting_down = True
        with self._lock:
            for jid, job in self._jobs.items():
                if job.status in _ACTIVE_STATES:
                    self._cancel_flags[jid] = True
                    if job.status == JobState.PENDING:
                        self._transition_state(job, JobState.CANCELLED)
                        job.progress_message = "Cancelled on shutdown"
        self.executor.shutdown(wait=wait, cancel_futures=True)

    def ensure_running(self):
        """Re-initialize executor if previously shut down (e.g. across TestClient lifespans)."""
        if self._shutting_down:
            self.executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="morphix-worker")
            self._shutting_down = False

    def _run_job(
        self,
        job_id: str,
        source_path: str,
        target_format: str,
        output_destination: Optional[str | Path],
        settings: Dict[str, Any],
        overwrite_policy: Optional[str]
    ):
        with self._lock:
            job = self._jobs.get(job_id)
        if not job:
            self._submission_gate.release()
            return

        job_temp_dir = config.temp_dir / "jobs" / job_id
        job_temp_dir.mkdir(parents=True, exist_ok=True)

        def is_cancelled() -> bool:
            with self._lock:
                return self._cancel_flags.get(job_id, False)

        def update_progress(pct: int, msg: str):
            with self._lock:
                if job.status in _TERMINAL_STATES:
                    return
                job.progress = pct
                job.progress_message = msg
                if pct < 10:
                    self._transition_state(job, JobState.PREPARING)
                elif pct >= 95:
                    self._transition_state(job, JobState.VALIDATING)
                else:
                    self._transition_state(job, JobState.RUNNING)

        try:
            if is_cancelled():
                raise JobCancelledError(job_id)

            update_progress(5, "Planning conversion...")
            planned = plan_conversion(
                source_path=source_path,
                target_format=target_format,
                output_destination=output_destination,
                raw_settings=settings,
                overwrite_policy=overwrite_policy
            )

            with self._lock:
                job.engine = planned.route.engine_name
                job.target_path = str(planned.target_path)
                job.warnings = planned.warnings

            result = execute_conversion(
                planned_job=planned,
                progress_callback=update_progress,
                is_cancelled_callback=is_cancelled
            )

            if is_cancelled():
                raise JobCancelledError(job_id)

            with self._lock:
                if self._transition_state(job, JobState.COMPLETED):
                    job.progress = 100
                    job.progress_message = "Completed"
                    job.duration_seconds = result.duration_seconds
                    job.source_size_bytes = result.source_size_bytes
                    job.output_size_bytes = result.output_size_bytes
                    job.target_path = str(result.output_path)
                    job.output_files = [str(f) for f in result.output_files]

        except JobCancelledError:
            with self._lock:
                self._transition_state(job, JobState.CANCELLED)
                job.progress_message = "Cancelled"
        except Exception as e:
            with self._lock:
                self._transition_state(job, JobState.FAILED)
                job.error_message = str(e)
                job.progress_message = f"Failed: {str(e)}"
        finally:
            shutil.rmtree(job_temp_dir, ignore_errors=True)
            self._submission_gate.release()
            self._prune_jobs()
            with self._lock:
                callbacks = list(self._on_job_completed_callbacks)
            for cb in callbacks:
                try:
                    cb(job)
                except Exception:
                    pass

    def _run_multi_image_pdf_job(
        self,
        job_id: str,
        image_paths: List[Path],
        target_path: Path,
        settings: Dict[str, Any]
    ):
        with self._lock:
            job = self._jobs.get(job_id)
        if not job:
            self._submission_gate.release()
            return

        job_temp_dir = config.temp_dir / "jobs" / job_id
        job_temp_dir.mkdir(parents=True, exist_ok=True)
        start_time = time.time()

        def is_cancelled() -> bool:
            with self._lock:
                return self._cancel_flags.get(job_id, False)

        def update_progress(pct: int, msg: str):
            with self._lock:
                if job.status in _TERMINAL_STATES:
                    return
                job.progress = pct
                job.progress_message = msg
                if pct < 10:
                    self._transition_state(job, JobState.PREPARING)
                elif pct >= 95:
                    self._transition_state(job, JobState.VALIDATING)
                else:
                    self._transition_state(job, JobState.RUNNING)

        try:
            if is_cancelled():
                raise JobCancelledError(job_id)

            update_progress(10, f"Converting {len(image_paths)} images to PDF...")
            from app.engines.pdf import PDFEngine
            from app.core.validation import validate_output_file

            result_path = PDFEngine.convert_images_to_pdf(
                image_paths=image_paths,
                output_path=target_path,
                settings=settings,
                progress_cb=update_progress
            )

            if is_cancelled():
                raise JobCancelledError(job_id)

            update_progress(95, "Validating PDF...")
            validate_output_file(result_path, expected_format="pdf", validation_type="pdf")

            duration = time.time() - start_time
            out_size = result_path.stat().st_size

            with self._lock:
                if self._transition_state(job, JobState.COMPLETED):
                    job.progress = 100
                    job.progress_message = "Completed"
                    job.duration_seconds = round(duration, 3)
                    job.output_size_bytes = out_size
                    job.target_path = str(result_path)
                    job.output_files = [str(result_path)]

        except JobCancelledError:
            with self._lock:
                self._transition_state(job, JobState.CANCELLED)
                job.progress_message = "Cancelled"
            if target_path.exists():
                try:
                    target_path.unlink()
                except Exception:
                    pass
        except Exception as e:
            with self._lock:
                self._transition_state(job, JobState.FAILED)
                job.error_message = str(e)
                job.progress_message = f"Failed: {str(e)}"
            if target_path.exists():
                try:
                    target_path.unlink()
                except Exception:
                    pass
        finally:
            shutil.rmtree(job_temp_dir, ignore_errors=True)
            self._submission_gate.release()
            self._prune_jobs()
            with self._lock:
                callbacks = list(self._on_job_completed_callbacks)
            for cb in callbacks:
                try:
                    cb(job)
                except Exception:
                    pass


# Singleton job manager instance
jobs = JobManager()
