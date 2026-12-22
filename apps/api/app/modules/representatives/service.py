import uuid
from datetime import date
from urllib.parse import urlparse

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Constituency, Department, Office, OfficeHolder
from app.db.models.enums import IssueCategory
from app.modules.posts.service import _labels
from app.modules.representatives.schemas import HolderOut, OfficeDetail, OfficeOut, ResponsibilityOut, RoutingOut

CONTACT_KEYS = {"email", "phone", "address", "website", "office_hours"}
SOCIAL_KEYS = {"x", "facebook", "instagram", "youtube", "koo", "website"}


def _safe_url(u: str | None) -> str | None:
    if not u:
        return None
    p = urlparse(u)
    return u if p.scheme in {"http", "https"} and p.netloc else None


def _strs(d: dict | None, allowed: set[str]) -> dict[str, str]:
    return {k: str(v) for k, v in (d or {}).items() if k in allowed and isinstance(v, str | int) and str(v).strip()}


def holder_out(h: OfficeHolder, today: date) -> HolderOut:
    return HolderOut(
        id=h.id,
        full_name=h.full_name,
        party=h.party,
        photo_url=_safe_url(h.photo_url),
        term_start=h.term_start,
        term_end=h.term_end,
        is_current=h.term_start <= today and (h.term_end is None or h.term_end >= today),
        official_contact=_strs(h.official_contact, CONTACT_KEYS),
        social_links={k: v for k, v in _strs(h.social_links, SOCIAL_KEYS).items() if _safe_url(v)},
        source_url=h.source_url,
        verified=h.verified_at is not None,
        verified_at=h.verified_at,
    )


# Areas that cover `:loc`: the area itself and every ancestor.
_COVER = "select a.id from locations a join locations t on a.path @> t.path where t.id = :loc"


_OFFICES_SQL = """
select o.id, coalesce(bool_and(cl.is_partial) filter (where cl.constituency_id is not null), false) as partial
from offices o
left join constituency_locations cl on cl.constituency_id = o.constituency_id and cl.location_id in (@COVER@)
left join department_jurisdictions dj on dj.department_id = o.department_id and dj.location_id in (@COVER@)
where o.location_id in (@COVER@) or cl.constituency_id is not null or dj.department_id is not null
group by o.id
""".replace("@COVER@", _COVER)


async def offices_covering(session: AsyncSession, loc_id: uuid.UUID) -> tuple[list[uuid.UUID], dict[uuid.UUID, bool]]:
    """Office ids whose published jurisdiction covers the area, plus which of them reach it only through a partial constituency."""
    rows = await session.execute(text(_OFFICES_SQL), {"loc": loc_id})
    ids, partial = [], {}
    for oid, p in rows:
        ids.append(oid)
        partial[oid] = bool(p)
    return ids, partial


async def build_offices(
    session: AsyncSession, ids: list[uuid.UUID], partial: dict[uuid.UUID, bool] | None = None, *, detail: bool = False
) -> list[OfficeOut] | list[OfficeDetail]:
    if not ids:
        return []
    today = date.today()
    offices = list((await session.execute(select(Office).where(Office.id.in_(ids)))).scalars())
    cons = {
        c.id: c
        for c in (
            await session.execute(
                select(Constituency).where(Constituency.id.in_({o.constituency_id for o in offices if o.constituency_id}))
            )
        ).scalars()
    }
    deps = {
        d.id: d
        for d in (
            await session.execute(
                select(Department).where(Department.id.in_({o.department_id for o in offices if o.department_id}))
            )
        ).scalars()
    }
    labels = await _labels(session, {o.location_id for o in offices if o.location_id})
    holders: dict[uuid.UUID, list[OfficeHolder]] = {}
    for h in (
        await session.execute(
            select(OfficeHolder).where(OfficeHolder.office_id.in_(ids)).order_by(OfficeHolder.term_start.desc())
        )
    ).scalars():
        holders.setdefault(h.office_id, []).append(h)
    order = {"national": 0, "state": 1, "district": 2, "local": 3}
    out = []
    for o in sorted(offices, key=lambda x: (order[x.level.value], x.title)):
        hs = [holder_out(h, today) for h in holders.get(o.id, [])]
        c = cons.get(o.constituency_id) if o.constituency_id else None
        base = dict(
            id=o.id,
            title=o.title,
            kind=o.kind,
            level=o.level,
            area=labels.get(o.location_id) if o.location_id else (c.name if c else None),
            constituency=c.name if c else None,
            constituency_partial=bool(partial and partial.get(o.id)),
            department=deps[o.department_id].name if o.department_id in deps else None,
            responsibilities=o.responsibilities,
            responsibilities_source_url=_safe_url(o.responsibilities_source_url),
            holders=[h for h in hs if h.is_current],
        )
        out.append(OfficeDetail(**base, past_holders=[h for h in hs if not h.is_current]) if detail else OfficeOut(**base))
    return out


async def search(session: AsyncSession, q: str, limit: int = 20) -> list[OfficeOut]:
    term = q.strip().replace("%", "").replace("_", "")
    if len(term) < 2:
        return []
    like = f"%{term}%"
    ids = (
        (
            await session.execute(
                text(
                    "select distinct o.id from offices o left join office_holders h on h.office_id = o.id "
                    "where o.title ilike :q or h.full_name ilike :q limit :n"
                ),
                {"q": like, "n": limit},
            )
        )
        .scalars()
        .all()
    )
    return await build_offices(session, list(ids))  # type: ignore[return-value]


# ---------------------------------------------------------------- routing
async def routing_rules(session: AsyncSession, loc_id: uuid.UUID, category: IssueCategory) -> list[tuple[RoutingOut, int]]:
    """Published rules covering the area, deepest area first. Ties at the same depth are all returned: a person decides, not us."""
    rows = (
        await session.execute(
            text(
                """
                select r.office_id, o.title, r.department_id, d.name, r.source_url, r.location_id, nlevel(a.path) as depth
                from category_routing r
                join locations a on a.id = r.location_id
                join locations t on t.id = :loc and a.path @> t.path
                left join offices o on o.id = r.office_id
                left join departments d on d.id = r.department_id
                where r.category = :cat
                order by depth desc, o.title nulls last, d.name nulls last
                """
            ),
            {"loc": loc_id, "cat": category.value},
        )
    ).all()
    labels = await _labels(session, {r[5] for r in rows})
    return [
        (
            RoutingOut(
                category=category,
                office_id=r[0],
                office=r[1],
                department_id=r[2],
                department=r[3],
                area=labels.get(r[5], ""),
                source_url=_safe_url(r[4]),
            ),
            r[6],
        )
        for r in rows
    ]


async def pick_rule(session: AsyncSession, loc_id: uuid.UUID, category: IssueCategory) -> RoutingOut | None:
    """The single most specific published rule, or None when none exists or the most specific level is ambiguous."""
    rules = await routing_rules(session, loc_id, category)
    if not rules:
        return None
    top = [r for r, d in rules if d == rules[0][1]]
    return top[0] if len(top) == 1 else None


async def responsibility_for(
    session: AsyncSession,
    office_id: uuid.UUID | None,
    dept_id: uuid.UUID | None,
    basis: str | None,
    source_url: str | None = None,
) -> ResponsibilityOut | None:
    if basis is None or (office_id is None and dept_id is None):
        return None
    office = await session.get(Office, office_id) if office_id else None
    dept = await session.get(Department, dept_id) if dept_id else None
    return ResponsibilityOut(
        office_id=office_id,
        office=office.title if office else None,
        department_id=dept_id,
        department=dept.name if dept else None,
        basis=basis,
        source_url=_safe_url(source_url),
    )
