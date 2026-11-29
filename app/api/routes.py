"""FastAPI route handlers for Morphix."""

import os
import sys
import io
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query
from fastapi.responses import FileResponse, JSONResponse, Response

from app.config import config, VERSION, APP_NAME
from app.core.registry import registry
from app.core.detector import detect_file_format, canonical_format
from app.core.metadata import inspect_file
from app.core.jobs import jobs, JobState
from app.core.file_registry import file_registry
from app.core.errors import SecurityError
from app.services.history import history
from app.services.presets import presets
from app.services.diagnostics import run_diagnostics
from app.api.models import ConvertRequest, BatchConvertRequest, ImagesToPdfRequest, SettingsUpdateRequest

router = APIRouter()


@router.get("/health")
def get_health():
    return {
        "status": "healthy",
        "app": APP_NAME,
        "version": VERSION,
        "offline": True
    }


@router.get("/capabilities")
def get_capabilities():
    """Return all formats, families, engines, and routes."""
    return {
        "formats": registry.get_all_supported_formats(),
        "engines": registry.get_engine_statuses(),
        "routes": [
            {
                "id": r.id,
                "engine": r.engine_name,
                "source_formats": r.source_formats,
                "target_formats": r.target_formats,
                "lossiness": r.lossiness,
                "metadata_preservation": r.metadata_preservation,
                "potential_info_loss": r.potential_info_loss,
                "warnings": r.warnings,
                "available": r.is_available(),
                "settings_schema": {
                    k: v.model_dump() for k, v in r.settings_schema.items()
                }
            }
            for r in registry.routes
        ]
    }


@router.get("/capabilities/targets")
def get_targets_for_format(source_format: str):
    """Return valid targets and settings for a given source format."""
    targets = registry.get_available_targets(source_format)
    return {"source_format": source_format, "targets": targets}


def _allowed_roots() -> List[Path]:
    roots = [config.temp_dir, config.data_dir]
    if config.settings.default_output_dir:
        roots.append(Path(config.settings.default_output_dir))
    return roots


def _resolve_registered_file(file_id: str) -> Path:
    try:
        resolved = file_registry.resolve(file_id)
        return file_registry.canonical_and_check(resolved, _allowed_roots())
    except SecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/inspect")
def inspect_file_endpoint(file_id: str = Form(...)):
    """Inspect uploaded file metadata by file_id."""
    file_p = _resolve_registered_file(file_id)
    if not file_p.exists():
        raise HTTPException(status_code=404, detail="File not found")
    try:
        data = inspect_file(file_p)
        data.pop("path", None)
        data["file_id"] = file_id
        data["available_targets"] = registry.get_available_targets(data["format"])
        return data
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


async def _stream_upload_to_disk(file: UploadFile, dest: Path, max_bytes: int) -> int:
    """Stream an UploadFile to disk while enforcing a strict byte limit."""
    written = 0
    try:
        with open(dest, "wb") as f:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(status_code=413, detail="Uploaded file exceeds maximum allowed size")
                f.write(chunk)
    except Exception:
        if dest.exists():
            try:
                dest.unlink()
            except Exception:
                pass
        raise
    return written


@router.post("/upload")
async def upload_file_endpoint(file: UploadFile = File(...)):
    """Upload a file to the local temp directory for processing."""
    import uuid
    from app.core.engine_limits import MAX_FILE_SIZE_BYTES

    display_name = Path(file.filename or "upload.bin").name
    suffix = Path(display_name).suffix
    temp_dir = config.temp_dir / "uploads"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_file = temp_dir / f"{uuid.uuid4().hex}{suffix}"

    await _stream_upload_to_disk(file, temp_file, MAX_FILE_SIZE_BYTES)

    detection = detect_file_format(temp_file)
    if detection.format_id == "unknown" or not registry.get_available_targets(detection.format_id):
        temp_file.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Unsupported or unrecognized file format")

    file_id = file_registry.register(temp_file, display_name)

    try:
        meta = inspect_file(temp_file)
        meta.pop("path", None)
        meta["file_id"] = file_id
        meta["available_targets"] = registry.get_available_targets(meta["format"])
        return {
            "uploaded": True,
            "file_id": file_id,
            "filename": display_name,
            "metadata": meta
        }
    except Exception as e:
        return {
            "uploaded": True,
            "file_id": file_id,
            "filename": display_name,
            "metadata": {"format": "unknown", "error": str(e), "available_targets": []}
        }


@router.post("/convert")
def submit_convert_job(req: ConvertRequest):
    """Queue a single conversion job."""
    src = _resolve_registered_file(req.source_file_id)
    if not src.exists():
        raise HTTPException(status_code=404, detail="Source file not found")

    output_dest = _resolve_registered_file(req.output_dir_id) if req.output_dir_id else None

    job = jobs.submit_job(
        source_path=src,
        target_format=req.target_format,
        output_destination=output_dest,
        settings=req.settings,
        overwrite_policy=req.overwrite_policy
    )
    return job.model_dump()


@router.post("/batch")
def submit_batch_convert_jobs(req: BatchConvertRequest):
    """Queue multiple conversion jobs."""
    submitted = []
    for item in req.items:
        src = _resolve_registered_file(item.source_file_id)
        if src.exists():
            output_dest = _resolve_registered_file(item.output_dir_id) if item.output_dir_id else None
            job = jobs.submit_job(
                source_path=src,
                target_format=item.target_format,
                output_destination=output_dest,
                settings=item.settings,
                overwrite_policy=item.overwrite_policy
            )
            submitted.append(job.model_dump())
    return {"submitted_count": len(submitted), "jobs": submitted}


@router.post("/pdf/from-images")
def convert_images_to_pdf_endpoint(req: ImagesToPdfRequest):
    """Combine multiple image files into a single PDF document."""
    if not req.image_file_ids:
        raise HTTPException(status_code=400, detail="No image file IDs provided.")
    paths = []
    for fid in req.image_file_ids:
        p = _resolve_registered_file(fid)
        if not p.exists():
            raise HTTPException(status_code=404, detail="Image file not found")
        paths.append(p)

    output_dest = _resolve_registered_file(req.output_dir_id) if req.output_dir_id else None

    job = jobs.submit_multi_image_pdf_job(
        image_paths=paths,
        output_destination=output_dest,
        settings=req.settings,
        title=req.title or "combined_images"
    )
    return job.model_dump()


@router.post("/pdf/upload-images")
async def upload_and_convert_images_to_pdf_endpoint(
    files: List[UploadFile] = File(...),
    dpi: int = Form(150),
    grayscale: bool = Form(False),
    title: str = Form("combined_images")
):
    """Directly upload multiple image files and merge them into a single PDF."""
    import uuid
    from app.core.engine_limits import (
        MAX_FILE_SIZE_BYTES,
        MAX_UPLOAD_AGGREGATE_BYTES,
        MAX_FILES_PER_REQUEST,
    )

    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded.")
    if len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(status_code=413, detail=f"Too many files (max {MAX_FILES_PER_REQUEST}).")

    temp_dir = config.temp_dir / "uploads"
    temp_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: List[Path] = []
    aggregate_bytes = 0

    try:
        for file in files:
            suffix = Path(file.filename or "image.png").suffix
            target = temp_dir / f"{uuid.uuid4().hex}{suffix}"
            written = await _stream_upload_to_disk(file, target, MAX_FILE_SIZE_BYTES)
            aggregate_bytes += written
            if aggregate_bytes > MAX_UPLOAD_AGGREGATE_BYTES:
                target.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="Total upload size exceeds aggregate limit")
            saved_paths.append(target)
    except Exception:
        for p in saved_paths:
            p.unlink(missing_ok=True)
        raise

    job = jobs.submit_multi_image_pdf_job(
        image_paths=saved_paths,
        settings={"dpi": dpi, "grayscale": grayscale},
        title=title
    )
    return job.model_dump()


@router.get("/jobs")
def list_jobs_endpoint():
    """List all current in-memory jobs."""
    return [j.model_dump() for j in jobs.list_jobs()]


@router.get("/jobs/{job_id}")
def get_job_endpoint(job_id: str):
    """Get single job status and progress."""
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.model_dump()


@router.post("/jobs/{job_id}/cancel")
def cancel_job_endpoint(job_id: str):
    """Cancel a running or pending conversion job."""
    success = jobs.cancel_job(job_id)
    return {
        "job_id": job_id,
        "cancelled": success,
        "message": "Job cancellation initiated" if success else "Job could not be cancelled"
    }


@router.get("/jobs/{job_id}/download")
def download_job_output(job_id: str):
    """Download converted output file."""
    job = jobs.get_job(job_id)
    if not job or not job.target_path:
        raise HTTPException(status_code=404, detail="Job or output not found")

    p = Path(job.target_path).resolve()
    if not p.exists():
        raise HTTPException(status_code=404, detail="Output file does not exist on disk")

    return FileResponse(
        path=str(p),
        filename=p.name,
        media_type="application/octet-stream"
    )


@router.get("/jobs/{job_id}/files")
def get_job_files_endpoint(job_id: str):
    """List all individual files generated by a conversion job."""
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    output_files = list(job.output_files) if job.output_files else []
    if not output_files and job.target_path:
        output_files = [job.target_path]

    file_items = []
    for idx, f_path_str in enumerate(output_files):
        p = Path(f_path_str).resolve()
        if p.exists():
            file_items.append({
                "index": idx + 1,
                "filename": p.name,
                "size_bytes": p.stat().st_size,
                "download_url": f"/api/jobs/{job_id}/download/{idx + 1}",
                "preview_url": f"/api/jobs/{job_id}/preview/{idx + 1}"
            })

    main_download_url = f"/api/jobs/{job_id}/download"
    return {
        "job_id": job_id,
        "is_multi_file": len(file_items) > 1,
        "total_files": len(file_items),
        "files": file_items,
        "target_path": job.target_path,
        "main_download_url": main_download_url
    }


@router.get("/jobs/{job_id}/download/{file_index}")
def download_specific_job_file(job_id: str, file_index: int):
    """Download an individual converted file from a multi-file job."""
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    output_files = list(job.output_files) if job.output_files else ([job.target_path] if job.target_path else [])
    if file_index < 1 or file_index > len(output_files):
        raise HTTPException(status_code=404, detail=f"File index {file_index} out of range (1-{len(output_files)})")

    p = Path(output_files[file_index - 1]).resolve()
    if not p.exists():
        raise HTTPException(status_code=404, detail="Output file does not exist on disk")

    return FileResponse(
        path=str(p),
        filename=p.name,
        media_type="application/octet-stream"
    )


@router.get("/jobs/{job_id}/preview/{file_index}")
def preview_specific_job_file(job_id: str, file_index: int):
    """Serve a converted page image for inline preview."""
    job = jobs.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    output_files = list(job.output_files) if job.output_files else ([job.target_path] if job.target_path else [])
    if file_index < 1 or file_index > len(output_files):
        raise HTTPException(status_code=404, detail=f"File index {file_index} out of range")

    p = Path(output_files[file_index - 1]).resolve()
    if not p.exists():
        raise HTTPException(status_code=404, detail="Output file does not exist on disk")

    ext = p.suffix.lower().lstrip(".")
    mime_map = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
        "gif": "image/gif",
        "bmp": "image/bmp",
        "tiff": "image/tiff",
        "txt": "text/plain",
        "pdf": "application/pdf"
    }
    media_type = mime_map.get(ext, "application/octet-stream")

    return FileResponse(
        path=str(p),
        filename=p.name,
        media_type=media_type
    )


@router.get("/preview/render")
def render_preview_endpoint(
    file_id: str = Query(...),
    page: int = Query(1),
    dark_mode: Optional[str] = Query(None),
    contrast: float = Query(1.05),
    dpi: int = Query(120),
    max_width: int = Query(900)
):
    """
    Renders an on-the-fly preview of an uploaded document (PDF) or image,
    optionally applying real-time Dark Mode / Reader Mode color palette transformations.
    """
    p = _resolve_registered_file(file_id)
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    fmt = detect_file_format(p).format_id
    total_pages = 1
    current_page = 1

    try:
        if fmt == "pdf":
            try:
                import pypdfium2 as pdfium
            except ImportError:
                raise HTTPException(status_code=500, detail="pypdfium2 is required for PDF previews")

            doc = pdfium.PdfDocument(str(p))
            total_pages = len(doc)
            if total_pages == 0:
                raise HTTPException(status_code=400, detail="PDF contains 0 pages")

            page_idx = max(0, min(page - 1, total_pages - 1))
            current_page = page_idx + 1

            scale = max(0.5, min(dpi / 72.0, 3.0))
            pil_img = doc[page_idx].render(scale=scale).to_pil()

            # Apply dark mode if requested
            if dark_mode and dark_mode.lower() not in ("none", "false", "off", "0", ""):
                from app.engines.pdf import PDFEngine
                pil_img = PDFEngine.apply_dark_mode_to_image(pil_img, dark_mode, contrast=contrast)

            # Limit width if excessive
            if pil_img.width > max_width:
                aspect = pil_img.height / pil_img.width
                new_w = max_width
                new_h = int(new_w * aspect)
                pil_img = pil_img.resize((new_w, new_h))

            if pil_img.mode != "RGB":
                pil_img = pil_img.convert("RGB")

            buf = io.BytesIO()
            pil_img.save(buf, format="JPEG", quality=85, optimize=True)
            return Response(
                content=buf.getvalue(),
                media_type="image/jpeg",
                headers={
                    "X-Total-Pages": str(total_pages),
                    "X-Current-Page": str(current_page),
                    "Cache-Control": "no-cache, no-store, must-revalidate"
                }
            )

        elif fmt in ("png", "jpg", "jpeg", "webp", "bmp", "tiff", "gif", "ico"):
            from PIL import Image
            pil_img = Image.open(p)
            if pil_img.mode in ("RGBA", "LA", "P"):
                bg_color = (24, 25, 28) if (dark_mode and dark_mode.lower() not in ("none", "false", "off", "0", "")) else (255, 255, 255)
                bg = Image.new("RGB", pil_img.size, bg_color)
                if pil_img.mode == "RGBA":
                    bg.paste(pil_img, mask=pil_img.split()[-1])
                else:
                    bg.paste(pil_img.convert("RGB"))
                pil_img = bg
            elif pil_img.mode != "RGB":
                pil_img = pil_img.convert("RGB")

            if dark_mode and dark_mode.lower() not in ("none", "false", "off", "0", ""):
                from app.engines.pdf import PDFEngine
                pil_img = PDFEngine.apply_dark_mode_to_image(pil_img, dark_mode, contrast=contrast)

            if pil_img.width > max_width:
                aspect = pil_img.height / pil_img.width
                new_w = max_width
                new_h = int(new_w * aspect)
                pil_img = pil_img.resize((new_w, new_h))

            buf = io.BytesIO()
            pil_img.save(buf, format="JPEG", quality=85, optimize=True)
            return Response(
                content=buf.getvalue(),
                media_type="image/jpeg",
                headers={
                    "X-Total-Pages": "1",
                    "X-Current-Page": "1",
                    "Cache-Control": "no-cache, no-store, must-revalidate"
                }
            )
        else:
            raise HTTPException(status_code=415, detail=f"Visual preview not supported for {fmt.upper()}")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Preview rendering failed: {str(e)}")


@router.get("/preview/info")
def get_preview_info_endpoint(file_id: str = Query(...)):
    """Retrieve preview capabilities and page count for a file."""
    p = _resolve_registered_file(file_id)
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    fmt = detect_file_format(p).format_id
    total_pages = 1
    if fmt == "pdf":
        try:
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(str(p))
            total_pages = len(doc)
        except Exception:
            pass

    return {
        "file_id": file_id,
        "filename": p.name,
        "format": fmt,
        "total_pages": total_pages,
        "supports_dark_mode": fmt in ("pdf", "png", "jpg", "jpeg", "webp", "bmp", "tiff"),
        "supports_visual_preview": fmt in ("pdf", "png", "jpg", "jpeg", "webp", "bmp", "tiff", "gif", "ico")
    }


@router.post("/open-folder")
def open_folder_endpoint(job_id: str = Form(...)):
    """Open output folder for a completed job in Windows Explorer or Linux file manager."""
    job = jobs.get_job(job_id)
    if not job or not job.target_path:
        raise HTTPException(status_code=404, detail="Job or output not found")
    p = Path(job.target_path).resolve()
    target_dir = p.parent if p.is_file() else p
    if not target_dir.exists():
        raise HTTPException(status_code=404, detail="Directory not found")

    try:
        if sys.platform == "win32":
            if p.is_file() and p.exists():
                subprocess.Popen(f'explorer /select,"{p}"', shell=False)
            else:
                os.startfile(str(target_dir))
        else:
            subprocess.Popen(["xdg-open", str(target_dir)])
        return {"opened": True}
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to open directory")


@router.get("/history")
def get_history_endpoint(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    status: Optional[str] = None,
    search: Optional[str] = None
):
    return history.list_history(limit=limit, offset=offset, status=status, search=search)


@router.delete("/history")
def clear_history_endpoint():
    count = history.clear_history()
    return {"cleared": count}


@router.get("/presets")
def list_presets_endpoint(category: Optional[str] = None):
    return [p.model_dump() for p in presets.list_presets(category=category)]


@router.post("/presets")
def create_preset_endpoint(preset_data: Dict[str, Any]):
    p = presets.create_preset(
        name=preset_data["name"],
        description=preset_data.get("description", ""),
        category=preset_data.get("category", "image"),
        target_format=preset_data["target_format"],
        settings=preset_data.get("settings", {})
    )
    return p.model_dump()


@router.delete("/presets/{preset_id}")
def delete_preset_endpoint(preset_id: str):
    success = presets.delete_preset(preset_id)
    if not success:
        raise HTTPException(status_code=400, detail="Cannot delete preset (preset not found or is built-in)")
    return {"deleted": True}


@router.get("/diagnostics")
def get_diagnostics_endpoint():
    return run_diagnostics()


@router.get("/settings")
def get_settings_endpoint():
    return config.settings.model_dump()


@router.post("/settings")
def update_settings_endpoint(req: SettingsUpdateRequest):
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    new_settings = config.update_settings(updates)
    return new_settings.model_dump()


@router.post("/settings/clean-temp")
def clean_temp_endpoint():
    cleaned = config.clean_temp_files()
    return {"cleaned_files_count": cleaned}
