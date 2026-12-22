"""Usage: python -m scripts.make_admin +91XXXXXXXXXX

Makes an existing account (one that has already signed in once) a super_admin and records it in the audit log.
This is the only way to create the first admin; everyone after that is granted from /admin/users.
"""

import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.models import AuditLog, User
from app.db.models.enums import UserRole, UserStatus


async def promote(session, phone: str) -> str:
    user = (await session.execute(select(User).where(User.phone_e164 == phone))).scalar_one_or_none()
    if user is None or user.status != UserStatus.active:
        return "no active account with that phone number: sign in once first"
    user.role = UserRole.super_admin
    session.add(AuditLog(actor_id=None, action="admin.bootstrap", target_type="user", target_id=user.id))
    await session.commit()
    return f"{phone} is now super_admin"


async def main(phone: str) -> int:
    engine = create_async_engine(get_settings().database_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        message = await promote(session, phone)
    await engine.dispose()
    print(message)
    return 0 if "now super_admin" in message else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(asyncio.run(main(sys.argv[1])))
