from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import get_settings
from app.core.deps import client_ip, current_user
from app.core.errors import AppError
from app.core.storage import ObjectStore, get_store
from app.db.models import AuditLog, Consent, MediaAsset, User, UserProfile
from app.db.models.enums import LocationLevel, MediaKind, ScanStatus
from app.db.session import get_session
from app.modules.geography import service as geo
from app.modules.geography.schemas import LocationOut
from app.modules.me import privacy
from app.modules.me.schemas import DeleteIn, LocationIn, MeOut, ProfileIn, ProfileOut, ProfilePatch

router = APIRouter(prefix="/me", tags=["me"])


async def _me(session: AsyncSession, user: User, store: ObjectStore | None = None) -> MeOut:
    profile = await session.get(UserProfile, user.id)
    store = store or get_store()
    avatar = await session.get(MediaAsset, profile.avatar_media_id) if profile and profile.avatar_media_id else None
    location, path = None, []
    if profile and profile.home_location_id:
        loc = await geo.get_location(session, profile.home_location_id)
        if loc:
            location = LocationOut.model_validate(loc)
            path = [LocationOut.model_validate(a) for a in await geo.ancestors_of(session, loc)] + [location]
    return MeOut(
        id=user.id,
        role=user.role,
        phone_last4=user.phone_e164[-4:] if user.phone_e164 else None,
        profile=(
            ProfileOut.model_validate(profile, from_attributes=True).model_copy(
                update={
                    "avatar_url": store.public_url(str(avatar.id), avatar.processed_key)
                    if avatar and avatar.processed_key and avatar.scan_status == ScanStatus.clean
                    else None
                }
            )
            if profile
            else None
        ),
        location=location,
        location_path=path,
        notice_version_required=get_settings().notice_version,
    )


@router.get("", response_model=MeOut)
async def get_me(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> MeOut:
    return await _me(session, user)


@router.post("/profile", response_model=MeOut, status_code=201)
async def create_profile(
    body: ProfileIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> MeOut:
    required = get_settings().notice_version
    if body.accept_notice_version != required:
        raise AppError("notice_version_mismatch", "Please review the latest privacy notice", 409)
    if await session.get(UserProfile, user.id):
        raise AppError("profile_exists", "Profile already exists", 409)
    session.add(UserProfile(user_id=user.id, username=body.username, display_name=body.display_name, bio=body.bio))
    session.add(Consent(user_id=user.id, purpose="account", notice_version=required, granted=True))
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            "username_taken", "That username is not available", 409, {"username": "That username is not available"}
        ) from exc
    return await _me(session, user)


@router.patch("/profile", response_model=MeOut)
async def patch_profile(
    body: ProfilePatch, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> MeOut:
    profile = await session.get(UserProfile, user.id)
    if profile is None:
        raise AppError("profile_required", "Create your profile first", 409)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("avatar_media_id"):
        a = await session.get(MediaAsset, changes["avatar_media_id"])
        if a is None or a.owner_id != user.id or a.kind != MediaKind.image or a.scan_status != ScanStatus.clean:
            raise AppError("invalid_media", "That picture is not available", 422, {"avatar_media_id": "Not available"})
    for key, value in changes.items():
        setattr(profile, key, value)
    await session.commit()
    return await _me(session, user)


@router.put("/location", response_model=MeOut)
async def set_location(
    body: LocationIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> MeOut:
    profile = await session.get(UserProfile, user.id)
    if profile is None:
        raise AppError("profile_required", "Create your profile first", 409)
    loc = await geo.get_location(session, body.location_id)
    if loc is None or not loc.is_active or loc.level == LocationLevel.country:
        raise AppError("invalid_location", "Choose a state, district or smaller area", 422, {"location_id": "Unknown location"})
    chain = await geo.ancestors_of(session, loc)
    ids = geo.denormalised_ids(chain, loc)
    profile.home_location_id = loc.id
    profile.state_id, profile.district_id, profile.block_id = ids["state_id"], ids["district_id"], ids["block_id"]
    await session.commit()
    return await _me(session, user)


@router.get("/export")
async def export_my_data(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)) -> Response:
    """A complete copy of your data as a JSON file (DPDP right of access)."""
    import json

    await rate_limit.hit(f"rl:export:d:{user.id}", limit=3, window_seconds=86400)
    data = await privacy.export(session, user)
    session.add(AuditLog(actor_id=user.id, action="privacy.export", target_type="user", target_id=user.id))
    await session.commit()
    return Response(
        json.dumps(data, ensure_ascii=False, indent=1),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="nagrik-my-data.json"', "Cache-Control": "no-store"},
    )


@router.post("/delete", status_code=204)
async def delete_my_account(
    body: DeleteIn,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    store: ObjectStore = Depends(get_store),
) -> None:
    """Erases your personal data now and cannot be undone (DPDP right to erasure)."""
    await rate_limit.hit(f"rl:erase:d:{user.id}", limit=3, window_seconds=86400)
    await privacy.erase(session, store, user, client_ip(request))
    response.delete_cookie("civic_refresh", path="/api/v1/auth")
