import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import get_redis
from app.db.models import AuditLog, Campaign, ConnectedSocialAccount, Hashtag, Issue, SocialPublishJob, SocialPublishLog, User
from app.db.models.enums import CampaignStatus, PostKind, PublishState, SocialPlatform
from app.modules.sharing import providers
from app.modules.sharing.schemas import JobOut, ShareConfig, ShareIn
from app.modules.social import service as social

STATE_TTL = 600


# ------------------------------------------------------------------ helpers
def sha(text: str, platform: str, url: str) -> str:
    return hashlib.sha256(f"{platform}\n{url}\n{text}".encode()).hexdigest()


def _log(session: AsyncSession, job_id: uuid.UUID, event: str, status: int | None = None, detail: dict | None = None) -> None:
    session.add(SocialPublishLog(job_id=job_id, event=event, http_status=status, detail=detail))


async def active_account(session: AsyncSession, user_id: uuid.UUID, platform: SocialPlatform) -> ConnectedSocialAccount | None:
    return await session.scalar(
        select(ConnectedSocialAccount)
        .where(
            ConnectedSocialAccount.user_id == user_id,
            ConnectedSocialAccount.platform == platform,
            ConnectedSocialAccount.revoked_at.is_(None),
        )
        .order_by(ConnectedSocialAccount.created_at.desc())
    )


def config(user_has_x: bool = False) -> ShareConfig:
    x = "api" if providers.x_configured() else "manual"
    meta = "api" if providers.meta_configured() else "manual"
    return ShareConfig(
        platforms={"x": x, "facebook": meta, "instagram": meta},
        note="Nothing is ever posted for you without a preview and your confirmation. Facebook can only be posted to a Page you manage, and Instagram only with a photo, to a professional account; otherwise we give you a link or text to share yourself.",
    )


def _external_url(job: SocialPublishJob) -> str | None:
    ext = job.external_post_id
    if not ext:
        return None
    if job.platform == SocialPlatform.x:
        return f"https://x.com/i/web/status/{ext}"
    if job.platform == SocialPlatform.facebook:
        return f"https://www.facebook.com/{ext}"
    return f"https://www.instagram.com/{ext}/" if ext.startswith("p/") else None


def _out(job: SocialPublishJob, url: str, mode: str, needs_photo: bool = False) -> JobOut:
    intent, note = (None, None)
    if mode == "manual":
        intent, note = providers.manual_intent(job.platform.value, job.preview_text, url, needs_photo)
    ext = _external_url(job)
    return JobOut(
        id=job.id,
        platform=job.platform,
        state=job.state,
        mode=mode,
        preview_text=job.preview_text,
        preview_sha=sha(job.preview_text, job.platform.value, url),
        share_url=url,
        intent_url=intent,
        manual_note=note,
        external_url=ext,
        created_at=job.created_at,
        confirmed_at=job.confirmed_at,
    )


def _url_for(job: SocialPublishJob) -> str:
    base = get_settings().public_base_url.rstrip("/")
    return f"{base}/campaigns/{job.campaign_id}" if job.campaign_id else f"{base}/post/{job.post_id}"


# ------------------------------------------------------------------ preview
async def _compose(session: AsyncSession, data: ShareIn) -> tuple[str, str, uuid.UUID | None, uuid.UUID | None]:
    base = get_settings().public_base_url.rstrip("/")
    if data.subject == "post":
        # viewer=None: only what an anonymous visitor could already read is shareable
        try:
            post = await social.visible_post(session, data.id, None)
        except AppError as exc:
            raise AppError("not_shareable", "Only public posts can be shared", 422) from exc
        if post.kind == PostKind.issue:
            issue = await session.get(Issue, post.id)
            text = issue.title if issue else post.body
        else:
            text = post.body
        return " ".join(text.split())[:200], f"{base}/post/{post.id}", post.id, None
    c = await session.get(Campaign, data.id)
    if c is None or c.status == CampaignStatus.removed:
        raise AppError("not_shareable", "Campaign not found", 422)
    tag = await session.get(Hashtag, c.hashtag_id)
    return f"{c.title} #{tag.display if tag else ''}".rstrip(" #"), f"{base}/campaigns/{c.id}", None, c.id


async def preview(session: AsyncSession, user: User, data: ShareIn) -> JobOut:
    suggested, url, post_id, campaign_id = await _compose(session, data)
    text = " ".join((data.text or suggested).split())
    if not text:
        raise AppError("empty_text", "Add some text to share", 422)
    api_ready = providers.x_configured() if data.platform == SocialPlatform.x else providers.meta_configured()
    account = await active_account(session, user.id, data.platform) if api_ready else None
    needs_photo = False
    if (
        account is not None
        and data.platform == SocialPlatform.instagram
        and (post_id is None or not await _first_image_url(session, post_id))
    ):
        account, needs_photo = None, True  # Instagram cannot publish text alone
    if data.platform == SocialPlatform.x:
        text = providers.fit_for_x(text, url)
    elif data.platform == SocialPlatform.instagram:
        text = text[: providers.IG_CAPTION_MAX - len(url) - 2]
    mode = "api" if account else "manual"
    job = SocialPublishJob(
        user_id=user.id,
        account_id=account.id if account else None,
        post_id=post_id,
        campaign_id=campaign_id,
        platform=data.platform,
        preview_text=text,
        idempotency_key=secrets.token_hex(24),
        state=PublishState.awaiting_confirmation if mode == "api" else PublishState.unsupported,
    )
    session.add(job)
    await session.flush()
    _log(session, job.id, "previewed", detail={"mode": mode})
    await session.commit()
    return _out(job, url, mode, needs_photo)


async def _first_image_url(session: AsyncSession, post_id: uuid.UUID) -> str | None:
    """A public address Instagram can fetch. Only clean, re-encoded images, and only when media is served from the CDN."""
    from app.core.storage import get_store
    from app.db.models import MediaAsset
    from app.db.models.enums import MediaKind, ScanStatus

    if get_settings().media_backend != "s3":
        return None
    a = await session.scalar(
        select(MediaAsset)
        .where(
            MediaAsset.post_id == post_id,
            MediaAsset.kind == MediaKind.image,
            MediaAsset.scan_status == ScanStatus.clean,
            MediaAsset.processed_key.is_not(None),
        )
        .order_by(MediaAsset.created_at)
    )
    return get_store().public_url(str(a.id), a.processed_key) if a else None


# ------------------------------------------------------------------ confirm → publish
async def _own_job(session: AsyncSession, user: User, job_id: uuid.UUID) -> SocialPublishJob:
    job = await session.get(SocialPublishJob, job_id)
    if job is None or job.user_id != user.id:
        raise AppError("not_found", "Share not found", 404)
    return job


async def confirm(session: AsyncSession, user: User, job_id: uuid.UUID, preview_sha: str) -> JobOut:
    job = await _own_job(session, user, job_id)
    url = _url_for(job)
    if job.state in (PublishState.published, PublishState.queued):
        return _out(job, url, "api")  # a repeated tap never posts twice
    if job.state != PublishState.awaiting_confirmation:
        raise AppError("not_confirmable", "This share can no longer be confirmed", 409)
    if not secrets.compare_digest(preview_sha, sha(job.preview_text, job.platform.value, url)):
        raise AppError("preview_changed", "The text changed. Review it again before posting.", 409)
    claimed = await session.execute(
        update(SocialPublishJob)
        .where(SocialPublishJob.id == job.id, SocialPublishJob.state == PublishState.awaiting_confirmation)
        .values(state=PublishState.queued, confirmed_at=datetime.now(UTC))
        .returning(SocialPublishJob.id)
    )
    if claimed.scalar_one_or_none() is None:  # lost a race with another tap
        await session.rollback()
        await session.refresh(job)
        return _out(job, url, "api")
    session.add(
        AuditLog(
            actor_id=user.id,
            action="share.confirm",
            target_type="social_publish_job",
            target_id=job.id,
            meta={"platform": job.platform.value},
        )
    )
    _log(session, job.id, "confirmed")
    await session.commit()
    await session.refresh(job)
    await _publish(session, job)
    await session.refresh(job)
    return _out(job, url, "api")


async def _publish(session: AsyncSession, job: SocialPublishJob) -> None:
    account = (
        await session.get(ConnectedSocialAccount, job.account_id, options=[undefer(ConnectedSocialAccount.token_ciphertext)])
        if job.account_id
        else None
    )
    if account is None or account.revoked_at is not None or not account.token_ciphertext:
        return await _fail(session, job, "account_not_connected", None)
    try:
        tokens = providers.unseal(account.token_ciphertext)
        if job.platform == SocialPlatform.x:
            expires = datetime.fromisoformat(tokens["expires_at"])
            if expires <= datetime.now(UTC):
                tokens = await providers.x_refresh(tokens)
                account.token_ciphertext = providers.seal(tokens)
                account.token_expires_at = datetime.fromisoformat(tokens["expires_at"])
            status, ext = await providers.x_post(tokens["access"], f"{job.preview_text}\n{_url_for(job)}")
        elif job.platform == SocialPlatform.facebook:
            status, ext = await providers.fb_post(tokens["access"], account.external_id, job.preview_text, _url_for(job))
        else:
            image = await _first_image_url(session, job.post_id) if job.post_id else None
            if image is None:
                return await _fail(session, job, "no_photo", None)
            status, media_id, permalink = await providers.ig_post(
                tokens["access"], account.external_id, image, f"{job.preview_text}\n\n{_url_for(job)}"
            )
            ext = None
            if media_id:
                path = urlparse(permalink or "").path.strip("/")
                ext = path if path.startswith("p/") else media_id
    except AppError as exc:
        return await _fail(session, job, exc.code, None)
    except Exception:  # noqa: BLE001  network errors etc.; the detail is deliberately not stored
        return await _fail(session, job, "network_error", None)
    if ext is None:
        return await _fail(session, job, "platform_rejected", status)
    job.state, job.external_post_id = PublishState.published, ext
    _log(session, job.id, "published", status)
    await session.commit()


async def _fail(session: AsyncSession, job: SocialPublishJob, reason: str, status: int | None) -> None:
    job.state = PublishState.failed
    _log(session, job.id, "failed", status, {"reason": reason})
    await session.commit()


async def cancel(session: AsyncSession, user: User, job_id: uuid.UUID) -> JobOut:
    job = await _own_job(session, user, job_id)
    if job.state == PublishState.awaiting_confirmation:
        job.state = PublishState.cancelled
        _log(session, job.id, "cancelled")
        await session.commit()
    elif job.state not in (PublishState.cancelled, PublishState.unsupported):
        raise AppError("not_cancellable", "This share has already been sent", 409)
    return _out(job, _url_for(job), "manual" if job.state == PublishState.unsupported else "api")


async def my_jobs(session: AsyncSession, user: User, limit: int = 20) -> list[JobOut]:
    rows = (
        await session.execute(
            select(SocialPublishJob)
            .where(SocialPublishJob.user_id == user.id)
            .order_by(SocialPublishJob.created_at.desc())
            .limit(limit)
        )
    ).scalars()
    return [_out(j, _url_for(j), "manual" if j.account_id is None else "api") for j in rows]


# ------------------------------------------------------------------ connecting X
async def start_connect(user: User) -> str:
    if not providers.x_configured():
        raise AppError("not_available", "Posting to X is not set up on this server", 503)
    state = secrets.token_urlsafe(24)
    verifier, challenge = providers.new_pkce()
    await get_redis().set(f"share:x:state:{state}", json.dumps({"user": str(user.id), "verifier": verifier}), ex=STATE_TTL)
    return providers.x_authorize_url(state, challenge)


async def finish_connect(session: AsyncSession, state: str, code: str) -> None:
    raw = await get_redis().getdel(f"share:x:state:{state}")  # single use
    if not raw:
        raise AppError("bad_state", "This sign-in link expired. Start again.", 400)
    saved = json.loads(raw)
    tokens = await providers.x_exchange(code, saved["verifier"])
    ext_id, handle = await providers.x_me(tokens["access"])
    uid = uuid.UUID(saved["user"])
    old = (
        (
            await session.execute(
                select(ConnectedSocialAccount).where(
                    ConnectedSocialAccount.user_id == uid,
                    ConnectedSocialAccount.platform == SocialPlatform.x,
                    ConnectedSocialAccount.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    for a in old:  # one live X account per person
        a.revoked_at, a.token_ciphertext = datetime.now(UTC), None
    await session.flush()
    existing = await session.scalar(
        select(ConnectedSocialAccount).where(
            ConnectedSocialAccount.user_id == uid,
            ConnectedSocialAccount.platform == SocialPlatform.x,
            ConnectedSocialAccount.external_id == ext_id,
        )
    )
    acct = existing or ConnectedSocialAccount(user_id=uid, platform=SocialPlatform.x, external_id=ext_id)
    acct.handle, acct.scopes, acct.revoked_at = handle, providers.X_SCOPES.split(), None
    acct.token_ciphertext, acct.token_expires_at = providers.seal(tokens), datetime.fromisoformat(tokens["expires_at"])
    session.add(acct)
    session.add(AuditLog(actor_id=uid, action="share.connect", target_type="connected_social_account", meta={"platform": "x"}))
    await session.commit()


# ------------------------------------------------------------------ connecting Facebook Pages / Instagram
PENDING_TTL = 900


async def start_connect_meta(user: User) -> str:
    if not providers.meta_configured():
        raise AppError("not_available", "Posting to Facebook and Instagram is not set up on this server", 503)
    state = secrets.token_urlsafe(24)
    await get_redis().set(f"share:meta:state:{state}", str(user.id), ex=STATE_TTL)
    return providers.meta_authorize_url(state)


async def finish_connect_meta(state: str, code: str) -> None:
    """Lists the person's Pages and holds them (encrypted) for 15 minutes while they choose. Nothing is connected yet."""
    uid = await get_redis().getdel(f"share:meta:state:{state}")  # single use
    if not uid:
        raise AppError("bad_state", "This sign-in link expired. Start again.", 400)
    pages = await providers.meta_pages(await providers.meta_exchange(code))
    await get_redis().set(f"share:meta:pending:{uid}", providers.seal({"pages": pages}), ex=PENDING_TTL)


async def pending_pages(user: User) -> list[dict]:
    raw = await get_redis().get(f"share:meta:pending:{user.id}")
    if not raw:
        return []
    return providers.unseal(raw.encode() if isinstance(raw, str) else raw)["pages"]


async def choose_page(session: AsyncSession, user: User, page_id: str, with_instagram: bool) -> list[SocialPlatform]:
    page = next((p for p in await pending_pages(user) if p["id"] == page_id), None)
    if page is None:
        raise AppError("not_found", "Choose a Page again: the list expired", 404)
    if with_instagram and not page["ig_id"]:
        raise AppError("no_instagram", "This Page has no Instagram professional account linked", 422)
    wanted = [(SocialPlatform.facebook, page["id"], page["name"])]
    if with_instagram:
        wanted.append((SocialPlatform.instagram, page["ig_id"], page["ig_username"]))
    for platform, ext_id, handle in wanted:
        for a in await session.scalars(
            select(ConnectedSocialAccount).where(
                ConnectedSocialAccount.user_id == user.id,
                ConnectedSocialAccount.platform == platform,
                ConnectedSocialAccount.revoked_at.is_(None),
            )
        ):  # one live account per platform
            a.revoked_at, a.token_ciphertext = datetime.now(UTC), None
        await session.flush()
        acct = await session.scalar(
            select(ConnectedSocialAccount).where(
                ConnectedSocialAccount.user_id == user.id,
                ConnectedSocialAccount.platform == platform,
                ConnectedSocialAccount.external_id == ext_id,
            )
        ) or ConnectedSocialAccount(user_id=user.id, platform=platform, external_id=ext_id)
        acct.handle, acct.scopes, acct.revoked_at = handle, providers.META_SCOPES.split(","), None
        acct.token_ciphertext, acct.token_expires_at = providers.seal({"access": page["token"]}), None
        session.add(acct)
        session.add(
            AuditLog(
                actor_id=user.id,
                action="share.connect",
                target_type="connected_social_account",
                meta={"platform": platform.value},
            )
        )
    await session.commit()
    await get_redis().delete(f"share:meta:pending:{user.id}")  # the Page tokens are not kept anywhere else
    return [w[0] for w in wanted]


async def accounts(session: AsyncSession, user: User) -> list[ConnectedSocialAccount]:
    return list(
        (
            await session.execute(
                select(ConnectedSocialAccount).where(
                    ConnectedSocialAccount.user_id == user.id, ConnectedSocialAccount.revoked_at.is_(None)
                )
            )
        ).scalars()
    )


async def disconnect(session: AsyncSession, user: User, account_id: uuid.UUID) -> None:
    a = await session.get(ConnectedSocialAccount, account_id)
    if a is None or a.user_id != user.id:
        raise AppError("not_found", "Account not found", 404)
    a.revoked_at, a.token_ciphertext, a.token_expires_at = (
        datetime.now(UTC),
        None,
        None,
    )  # the stored token is destroyed, not just hidden
    await session.execute(
        update(SocialPublishJob)
        .where(SocialPublishJob.account_id == a.id, SocialPublishJob.state == PublishState.awaiting_confirmation)
        .values(state=PublishState.cancelled)
    )
    session.add(AuditLog(actor_id=user.id, action="share.disconnect", target_type="connected_social_account", target_id=a.id))
    await session.commit()
