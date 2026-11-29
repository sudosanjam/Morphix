"""Unit tests for upload size, count, and content validation limits."""

import io
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app, MORPHIX_CSRF_TOKEN

client = TestClient(app)
CSRF = {"X-Morphix-Token": MORPHIX_CSRF_TOKEN}


def test_upload_exceeding_max_file_size_rejected():
    with patch("app.core.engine_limits.MAX_FILE_SIZE_BYTES", 10):
        resp = client.post(
            "/api/upload",
            files={"file": ("big.txt", io.BytesIO(b"A" * 50), "text/plain")},
            headers=CSRF,
        )
    assert resp.status_code == 413


def test_upload_images_exceeding_max_count_rejected():
    with patch("app.core.engine_limits.MAX_FILES_PER_REQUEST", 2):
        files = [
            ("files", (f"img{i}.png", io.BytesIO(b"\x89PNG\r\n\x1a\n"), "image/png"))
            for i in range(3)
        ]
        resp = client.post("/api/pdf/upload-images", files=files, headers=CSRF)
    assert resp.status_code == 413


def test_upload_unknown_binary_rejected():
    resp = client.post(
        "/api/upload",
        files={"file": ("random.xyz", io.BytesIO(b"\x00\x01\x02\x03\xff\xfe"), "application/octet-stream")},
        headers=CSRF,
    )
    assert resp.status_code == 400
