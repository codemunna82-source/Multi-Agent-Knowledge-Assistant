"""API server for the browser end-to-end tests (apps/web/e2e). LOCAL ONLY.

Migrates the database it is pointed at, loads the fake test geography, and serves with an SMS sender that writes one-time codes
to a file so the test browser can sign in. Refuses to start unless CIVIC_ENV is local or test.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings

API_DIR = Path(__file__).resolve().parent.parent
OTP_FILE = Path(os.environ.get("CIVIC_E2E_OTP_FILE", "/tmp/civic-e2e-otp.json"))  # noqa: S108


def _record(phone_e164: str, code: str) -> None:
    data = json.loads(OTP_FILE.read_text()) if OTP_FILE.exists() else {}
    data[phone_e164] = code
    OTP_FILE.write_text(json.dumps(data))


class FileSms:
    async def send_otp(self, phone_e164: str, code: str) -> None:
        _record(phone_e164, code)

    async def send_notice(self, phone_e164: str, text: str) -> None:
        return None


def main() -> None:
    settings = get_settings()
    if settings.env not in {"local", "test"}:
        sys.exit("e2e_server refuses to run outside CIVIC_ENV=local/test")
    OTP_FILE.write_text("{}")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API_DIR, check=True)  # noqa: S603
    from app.db.models.enums import LocationLevel
    from app.modules.geography.importer import import_boundaries, import_hierarchy

    fixtures = API_DIR / "tests" / "fixtures" / "lgd_test"
    with Session(create_engine(settings.database_url.replace("+asyncpg", "+psycopg"))) as session:
        already = session.execute(
            __import__("sqlalchemy").text("select count(*) from locations where lgd_code like 'T-%'")
        ).scalar()
        if not already:
            report = import_hierarchy(session, fixtures / "hierarchy.csv")
            assert not report.errors, report.errors
            import_boundaries(session, fixtures / "koderma.geojson", LocationLevel.district)
            import_boundaries(session, fixtures / "koderma.geojson", LocationLevel.block)
    import app.modules.auth.sms as sms

    sms._sender = FileSms()
    from app.main import create_app

    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.environ.get("PORT", "8100")), log_level="warning")


if __name__ == "__main__":
    main()
