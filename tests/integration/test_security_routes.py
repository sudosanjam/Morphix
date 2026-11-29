"""Integration tests for Phase 1 security routes and file_id authorization."""

import io
import time
from fastapi.testclient import TestClient

from app.main import app, MORPHIX_CSRF_TOKEN


client = TestClient(app)
CSRF_HEADERS = {"X-Morphix-Token": MORPHIX_CSRF_TOKEN}
FAKE_ID = "0" * 32


def test_inspect_unknown_file_id_rejected():
    resp = client.post("/api/inspect", data={"file_id": FAKE_ID}, headers=CSRF_HEADERS)
    assert resp.status_code in (400, 403, 404)


def test_convert_unknown_file_id_rejected():
    resp = client.post(
        "/api/convert",
        json={"source_file_id": FAKE_ID, "target_format": "png"},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code in (400, 403, 404)


def test_pdf_from_images_unknown_file_ids_rejected():
    resp = client.post(
        "/api/pdf/from-images",
        json={"image_file_ids": [FAKE_ID]},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code in (400, 403, 404)


def test_preview_render_unknown_file_id_rejected():
    resp = client.get(f"/api/preview/render?file_id={FAKE_ID}")
    assert resp.status_code in (400, 403, 404)


def test_preview_info_unknown_file_id_rejected():
    resp = client.get(f"/api/preview/info?file_id={FAKE_ID}")
    assert resp.status_code in (400, 403, 404)


def test_open_folder_unknown_job_id_rejected():
    resp = client.post("/api/open-folder", data={"job_id": "nonexistent-job"}, headers=CSRF_HEADERS)
    assert resp.status_code == 404


def test_convert_raw_path_in_source_file_id_rejected():
    resp = client.post(
        "/api/convert",
        json={"source_file_id": "C:/Windows/System32/cmd.exe", "target_format": "txt"},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 422


def test_cors_evil_origin_rejected():
    resp = client.get("/api/health", headers={"Origin": "http://evil.local"})
    assert "access-control-allow-origin" not in resp.headers


def test_upload_returns_file_id_and_no_path():
    resp = client.post(
        "/api/upload",
        files={"file": ("hello.txt", io.BytesIO(b"hello world"), "text/plain")},
        headers=CSRF_HEADERS,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["uploaded"] is True
    assert "file_id" in data
    assert "path" not in data
    assert "path" not in data.get("metadata", {})


def test_full_roundtrip_upload_convert_download():
    # 1. Upload a text file
    up = client.post(
        "/api/upload",
        files={"file": ("roundtrip.txt", io.BytesIO(b"Hello Morphix"), "text/plain")},
        headers=CSRF_HEADERS,
    )
    assert up.status_code == 200
    file_id = up.json()["file_id"]

    # 2. Convert txt -> html
    conv = client.post(
        "/api/convert",
        json={"source_file_id": file_id, "target_format": "html"},
        headers=CSRF_HEADERS,
    )
    assert conv.status_code == 200
    job_id = conv.json()["id"]

    # 3. Poll until completed
    for _ in range(30):
        st = client.get(f"/api/jobs/{job_id}").json()
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert st["status"] == "completed"

    # 4. Check /jobs/{id}/files has no "path" keys
    files_resp = client.get(f"/api/jobs/{job_id}/files")
    assert files_resp.status_code == 200
    for item in files_resp.json()["files"]:
        assert "path" not in item

    # 5. Download output
    dl = client.get(f"/api/jobs/{job_id}/download")
    assert dl.status_code == 200
    assert b"Hello Morphix" in dl.content
