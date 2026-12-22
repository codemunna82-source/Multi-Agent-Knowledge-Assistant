import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def client(engine):
    from app.main import create_app

    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as c:
        yield c


async def test_health_has_request_id_and_security_headers(client):
    r = await client.get("/api/v1/health", headers={"X-Request-ID": "abc"})
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert r.headers["x-request-id"] == "abc"
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_ready_reports_extensions(client):
    r = await client.get("/api/v1/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["postgis"] and body["pgvector"]


async def test_error_envelope_for_unknown_route(client):
    r = await client.get("/api/v1/nope")
    assert r.status_code == 404
    assert set(r.json()) == {"code", "message", "field_errors", "request_id"}
