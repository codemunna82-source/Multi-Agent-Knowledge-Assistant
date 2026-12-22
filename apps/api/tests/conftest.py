"""Tests run against a real PostgreSQL with PostGIS + pgvector (same as production).

CIVIC_TEST_DATABASE_URL must point at an EMPTY database; the suite migrates it,
and tears the schema down afterwards.
"""

import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

TEST_URL = os.environ.get("CIVIC_TEST_DATABASE_URL", "postgresql+asyncpg://civic:civic@localhost:5432/civic_test")
os.environ["CIVIC_DATABASE_URL"] = TEST_URL
os.environ["CIVIC_ENV"] = "test"
os.environ.setdefault("CIVIC_REDIS_URL", "redis://localhost:6379/15")
API_DIR = Path(__file__).resolve().parents[1]


def _alembic(*args: str) -> None:
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=API_DIR, check=True, env=os.environ.copy())


@pytest.fixture(scope="session")
def engine() -> Iterator[sa.Engine]:
    _alembic("upgrade", "head")
    eng = sa.create_engine(TEST_URL.replace("+asyncpg", "+psycopg"))
    yield eng
    eng.dispose()
    _alembic("downgrade", "base")


@pytest.fixture
def db(engine: sa.Engine) -> Iterator[Session]:
    """Each test runs in a transaction that is rolled back."""
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn)
    yield session
    session.close()
    trans.rollback()
    conn.close()


@pytest.fixture
def make_user(db: Session):
    from app.db.models import User, UserProfile

    def _make(name: str | None = None) -> User:
        name = name or f"u{uuid.uuid4().hex[:8]}"
        u = User(phone_e164=f"+91{uuid.uuid4().int % 10**10:010d}")
        db.add(u)
        db.flush()
        db.add(UserProfile(user_id=u.id, username=name, display_name=name))
        db.flush()
        return u

    return _make


# ---------------------------------------------------------------------------------------------
# API-level fixtures
# ---------------------------------------------------------------------------------------------
FIXTURES = API_DIR / "tests" / "fixtures" / "lgd_test"  # clearly fake codes (T-...) and boxes, NOT real boundaries


class CapturingSms:
    def __init__(self) -> None:
        self.codes: dict[str, str] = {}
        self.sent = 0
        self.notices: list[tuple[str, str]] = []

    async def send_notice(self, phone_e164: str, text: str) -> None:
        self.notices.append((phone_e164, text))

    async def send_otp(self, phone_e164: str, code: str) -> None:
        self.codes[phone_e164] = code
        self.sent += 1


@pytest.fixture(scope="session")
def geo_data(engine: sa.Engine) -> dict:
    """Loads the fake hierarchy once; the schema is dropped at session end."""
    from app.db.models.enums import LocationLevel
    from app.modules.geography.importer import import_boundaries, import_hierarchy

    with Session(engine) as session:
        report = import_hierarchy(session, FIXTURES / "hierarchy.csv")
        assert not report.errors, report.errors
        import_boundaries(session, FIXTURES / "koderma.geojson", LocationLevel.district)
        import_boundaries(session, FIXTURES / "koderma.geojson", LocationLevel.block)
        ids = {
            code: str(i)
            for code, i in session.execute(sa.text("select lgd_code, id from locations where lgd_code like 'T-%'")).all()
        }
    return ids


@pytest.fixture
def sms() -> CapturingSms:
    return CapturingSms()


@pytest.fixture
async def client(engine: sa.Engine, sms: CapturingSms):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core import rate_limit
    from app.core.config import get_settings
    from app.db.session import get_session
    from app.main import create_app
    from app.modules.auth.sms import get_sms_sender

    rate_limit._client = None
    redis = rate_limit.get_redis()
    keys = [k async for k in redis.scan_iter("rl:*")]
    if keys:
        await redis.delete(*keys)

    app = create_app()
    eng = create_async_engine(get_settings().database_url, poolclass=NullPool)
    maker = async_sessionmaker(eng, expire_on_commit=False)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_sms_sender] = lambda: sms
    import app.modules.auth.sms as sms_module

    sms_module._sender = sms  # code that sends notices outside a request uses get_sms_sender() directly
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        c.app = app  # type: ignore[attr-defined]
        yield c
    await eng.dispose()
    await redis.aclose()
    rate_limit._client = None
    _ = AsyncSession


_phone_counter = iter(range(10**9, 10**10))


@pytest.fixture
def phone() -> str:
    import uuid as _u

    n = 6_000_000_000 + (_u.uuid4().int % 3_999_999_999)
    return f"{n}"


async def login(client, sms: CapturingSms, phone: str) -> dict:
    """Full OTP login. Returns {'headers': {...}, 'body': {...}}."""
    r = await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    assert r.status_code == 200, r.text
    e164 = "+91" + phone[-10:]
    r = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": sms.codes[e164]})
    assert r.status_code == 200, r.text
    body = r.json()
    return {"headers": {"Authorization": f"Bearer {body['access_token']}"}, "body": body}


async def make_member(client, sms, phone: str, location_id: str | None = None, username: str | None = None) -> dict:
    """Signed-in user with a profile (and optionally a home location). Returns {'headers', 'username'}."""
    ok = await login(client, sms, phone)
    username = username or f"u{phone[-9:]}"
    r = await client.post(
        "/api/v1/me/profile",
        json={"username": username, "display_name": f"User {phone[-4:]}", "accept_notice_version": "2026-12-v1"},
        headers=ok["headers"],
    )
    assert r.status_code == 201, r.text
    if location_id:
        r = await client.put("/api/v1/me/location", json={"location_id": location_id}, headers=ok["headers"])
        assert r.status_code == 200, r.text
    return {"headers": ok["headers"], "username": username}


async def upload_media(client, headers: dict, data: bytes, mime: str = "image/jpeg", declared_size: int | None = None) -> dict:
    r = await client.post(
        "/api/v1/media/uploads", json={"mime_type": mime, "size_bytes": declared_size or len(data)}, headers=headers
    )
    assert r.status_code == 201, r.text
    up = r.json()
    put = await client.put(up["upload_url"], content=data, headers={**headers, "Content-Type": mime})
    assert put.status_code == 204, put.text
    done = await client.post(f"/api/v1/media/{up['id']}/complete", headers=headers)
    assert done.status_code == 200, done.text
    return done.json()


async def new_phone_user(client, sms, location_id=None):
    import uuid as _u

    phone = f"{6_000_000_000 + (_u.uuid4().int % 3_999_999_999)}"
    return await make_member(client, sms, phone, location_id)


@pytest.fixture(scope="session")
def reps_data(engine: sa.Engine, geo_data: dict) -> dict:
    """Loads the fake representatives fixtures (all names and URLs are example.test placeholders)."""
    from app.modules.representatives.importer import import_directory

    with Session(engine) as session:
        report = import_directory(session, FIXTURES.parent / "reps_test")
        assert not report.errors, report.errors
        offices = dict(session.execute(sa.text("select title, id from offices")).all())
    return {k: str(v) for k, v in offices.items()}
