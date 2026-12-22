import base64
import uuid

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Location
from app.db.models.enums import LocationLevel

# Rank defines "deeper than". A child must rank strictly deeper than its parent.
# States differ in which levels exist, so levels may be skipped but never reversed.
LEVEL_RANK = {
    LocationLevel.country: 0,
    LocationLevel.state: 1,
    LocationLevel.division: 2,
    LocationLevel.district: 3,
    LocationLevel.subdivision: 4,
    LocationLevel.block: 5,
    LocationLevel.local_body: 6,
    LocationLevel.ward: 7,
    LocationLevel.village: 8,
}


def encode_cursor(name: str, id_: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(f"{id_}|{name}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[str, uuid.UUID]:
    raw = base64.urlsafe_b64decode(cursor.encode()).decode()
    id_, _, name = raw.partition("|")
    return name, uuid.UUID(id_)


async def get_location(session: AsyncSession, id_: uuid.UUID) -> Location | None:
    return await session.get(Location, id_)


async def ancestors_of(session: AsyncSession, loc: Location) -> list[Location]:
    rows = await session.execute(
        select(Location)
        .where(text("locations.path @> (select path from locations where id = :i)").bindparams(i=loc.id), Location.id != loc.id)
        .order_by(text("nlevel(locations.path)"))
    )
    return list(rows.scalars())


async def has_children(session: AsyncSession, id_: uuid.UUID) -> bool:
    return (
        await session.execute(select(select(Location.id).where(Location.parent_id == id_, Location.is_active).exists()))
    ).scalar_one()


async def children_page(
    session: AsyncSession, parent_id: uuid.UUID, limit: int, cursor: str | None, level: LocationLevel | None
) -> tuple[list[Location], str | None]:
    q = select(Location).where(Location.parent_id == parent_id, Location.is_active)
    if level:
        q = q.where(Location.level == level)
    if cursor:
        name, last_id = decode_cursor(cursor)
        q = q.where(or_(Location.name_en > name, and_(Location.name_en == name, Location.id > last_id)))
    rows = list((await session.execute(q.order_by(Location.name_en, Location.id).limit(limit + 1))).scalars())
    nxt = None
    if len(rows) > limit:
        rows = rows[:limit]
        nxt = encode_cursor(rows[-1].name_en, rows[-1].id)
    return rows, nxt


async def list_states(session: AsyncSession) -> list[Location]:
    return list(
        (
            await session.execute(
                select(Location).where(Location.level == LocationLevel.state, Location.is_active).order_by(Location.name_en)
            )
        ).scalars()
    )


async def search(
    session: AsyncSession, q: str, level: LocationLevel | None, within: uuid.UUID | None, limit: int
) -> list[Location]:
    pattern = f"%{q.replace('%', r'\%').replace('_', r'\_')}%"
    stmt = (
        select(Location)
        .where(
            Location.is_active,
            Location.level != LocationLevel.country,
            or_(Location.name_en.ilike(pattern), Location.name_hi.ilike(pattern)),
        )
        .order_by(
            # exact and prefix matches first, then closest by trigram similarity
            (func.lower(Location.name_en) == q.lower()).desc(),
            Location.name_en.ilike(f"{q}%").desc(),
            func.similarity(Location.name_en, q).desc(),
            Location.name_en,
        )
        .limit(limit)
    )
    if level:
        stmt = stmt.where(Location.level == level)
    if within:
        stmt = stmt.where(text("locations.path <@ (select path from locations where id = :w)").bindparams(w=within))
    return list((await session.execute(stmt)).scalars())


async def resolve_point(session: AsyncSession, lat: float, lng: float) -> Location | None:
    """Deepest location whose boundary contains the point. Many villages have no polygon,
    so the answer may be a block or district: callers must let the user refine."""
    row = (
        await session.execute(
            select(Location)
            .where(
                Location.is_active,
                Location.geom.is_not(None),
                func.ST_Contains(Location.geom, func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326)),
            )
            .order_by(text("nlevel(locations.path) desc"))
            .limit(1)
        )
    ).scalar_one_or_none()
    return row


def denormalised_ids(chain: list[Location], loc: Location) -> dict[str, uuid.UUID | None]:
    """Ids for state/district/block taken from the ancestor chain (and the node itself)."""
    out: dict[str, uuid.UUID | None] = {"state_id": None, "district_id": None, "block_id": None}
    for node in [*chain, loc]:
        key = {LocationLevel.state: "state_id", LocationLevel.district: "district_id", LocationLevel.block: "block_id"}.get(
            node.level
        )
        if key:
            out[key] = node.id
    return out
