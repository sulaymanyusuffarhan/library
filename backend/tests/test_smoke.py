"""API smoke tests: health, OpenAPI, error envelope, security headers."""
from __future__ import annotations


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("ok", "degraded")
    assert body["database"] is True


def test_openapi_available(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    spec = r.json()
    assert spec["info"]["title"] == "TBC MAX API"
    # key routes documented
    paths = spec["paths"]
    for p in ("/api/v1/auth/login", "/api/v1/catalog/items", "/api/v1/billing/checkout",
              "/api/v1/admin/content", "/api/v1/media/assets", "/api/v1/playback/token"):
        assert p in paths, p


def test_error_envelope_shape(client):
    r = client.get("/api/v1/catalog/items/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert "error" in body and body["error"]["code"] == "not_found"


def test_validation_error_envelope(client, super_headers):
    r = client.post("/api/v1/admin/content", headers=super_headers, json={"slug": "A", "title": ""})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_security_headers_present(client):
    r = client.get("/api/v1/health")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
