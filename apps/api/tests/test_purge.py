import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import OtpChallenge, RefreshToken
from scripts.purge_expired import purge
from tests.conftest import TEST_URL, new_phone_user


async def test_purge_removes_only_dead_login_records(client, sms, engine):
    import sqlalchemy as sa

    u = await new_phone_user(client, sms)
    now = datetime.now(UTC)
    with engine.connect() as c:
        user_id = c.execute(sa.text("select user_id from user_profiles where username=:n"), {"n": u["username"]}).scalar()
    tag = uuid.uuid4().hex
    aeng = create_async_engine(TEST_URL)
    async with async_sessionmaker(aeng, expire_on_commit=False)() as s:
        s.add_all(
            [
                OtpChallenge(phone_e164="+910000000001", code_hash=f"old{tag}"[:64], expires_at=now - timedelta(days=2)),
                OtpChallenge(phone_e164="+910000000002", code_hash=f"new{tag}"[:64], expires_at=now + timedelta(minutes=5)),
                RefreshToken(user_id=user_id, family_id=uuid.uuid4(), token_hash=f"old{tag}", expires_at=now - timedelta(days=8)),
                RefreshToken(
                    user_id=user_id,
                    family_id=uuid.uuid4(),
                    token_hash=f"rev{tag}",
                    expires_at=now + timedelta(days=3),
                    revoked_at=now,
                ),
            ]
        )
        await s.commit()
        result = await purge(s)
    await aeng.dispose()
    assert result["otp_challenges"] >= 1 and result["refresh_tokens"] >= 1
    with engine.connect() as c:
        left = {
            r[0]
            for r in c.execute(sa.text("select code_hash from otp_challenges where code_hash like :t"), {"t": f"%{tag}"[:60]})
        }
        toks = {
            r[0] for r in c.execute(sa.text("select token_hash from refresh_tokens where token_hash like :t"), {"t": f"%{tag}"})
        }
    assert left == {f"new{tag}"[:64]} and toks == {f"rev{tag}"}
