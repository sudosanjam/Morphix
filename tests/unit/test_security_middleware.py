"""Unit tests for app.main security middleware (Host, CSRF, CSP, CORS)."""

from fastapi.testclient import TestClient

from app.main import app, MORPHIX_CSRF_TOKEN


client = TestClient(app)


def test_valid_host_header_passes():
    resp = client.get("/api/health", headers={"Host": "127.0.0.1:7474"})
    assert resp.status_code == 200
    assert "Content-Security-Policy" in resp.headers


def test_remote_host_header_rejected():
    resp = client.get("/api/health", headers={"Host": "evil.example.com:7474"})
    assert resp.status_code == 400


def test_state_changing_request_without_csrf_rejected():
    resp = client.post("/api/settings/clean-temp")
    assert resp.status_code == 403


def test_state_changing_request_with_wrong_csrf_rejected():
    resp = client.post("/api/settings/clean-temp", headers={"X-Morphix-Token": "wrong-token"})
    assert resp.status_code == 403


def test_state_changing_request_with_valid_csrf_passes():
    resp = client.post("/api/settings/clean-temp", headers={"X-Morphix-Token": MORPHIX_CSRF_TOKEN})
    assert resp.status_code == 200


def test_get_request_without_csrf_passes():
    resp = client.get("/api/health")
    assert resp.status_code == 200
