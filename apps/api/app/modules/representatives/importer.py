"""Idempotent import of constituencies, offices, holders and routing rules from reviewed CSV files.

The platform ships NO representative data of its own: names, terms and responsibilities must come from official publications
(Election Commission of India, Lok Sabha / Rajya Sabha / state assembly sites, municipal and district websites). So:

* every holder row needs a `source_url` (http/https) and a `term_start`; rows without are rejected, not guessed;
* imported holders are always UNVERIFIED. A reviewer verifies each one through the API, which records who and when;
* routing rows need a `source_url` too, and point at an office or department that already exists in the files.

Files (all optional, UTF-8, header row required), in this order of dependency:
  constituencies.csv  kind,state_lgd,code,name,delimitation_year,location_lgds,partial
  departments.csv     name,level,state_lgd,website,source_url,jurisdiction_lgds
  offices.csv         title,kind,level,location_lgd,constituency_kind,constituency_state_lgd,constituency_code,department,responsibilities,responsibilities_source_url
  holders.csv         office_title,office_area,full_name,party,term_start,term_end,source_url,email,phone,website,photo_url
  routing.csv         category,location_lgd,office_title,office_area,department,source_url
`office_area` is the location_lgd / constituency code that disambiguates two offices with the same title. Lists use `;`.
"""

import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    CategoryRouting,
    Constituency,
    ConstituencyLocation,
    Department,
    DepartmentJurisdiction,
    Location,
    Office,
    OfficeHolder,
)
from app.db.models.enums import ConstituencyKind, IssueCategory, OfficeKind, OfficeLevel


@dataclass
class Report:
    created: int = 0
    unchanged: int = 0
    errors: list[str] = field(default_factory=list)


def _rows(path: Path):
    if not path.exists():
        return
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for i, row in enumerate(csv.DictReader(fh), start=2):
            yield i, {k.strip(): (v or "").strip() for k, v in row.items() if k}


def _url(v: str) -> str | None:
    p = urlparse(v)
    return v if p.scheme in {"http", "https"} and p.netloc else None


def _date(v: str) -> date | None:
    try:
        return date.fromisoformat(v) if v else None
    except ValueError:
        return None


def import_directory(session: Session, folder: Path, *, dry_run: bool = False) -> Report:
    rep = Report()
    locs = {code: i for code, i in session.execute(select(Location.lgd_code, Location.id)).all() if code}

    def loc(code: str, where: str) -> object | None:
        if not code:
            return None
        if code not in locs:
            rep.errors.append(f"{where}: unknown location code {code!r}")
        return locs.get(code)

    def err(where: str, msg: str) -> None:
        rep.errors.append(f"{where}: {msg}")

    for i, r in _rows(folder / "constituencies.csv"):
        w = f"constituencies.csv:{i}"
        try:
            kind = ConstituencyKind(r["kind"])
        except ValueError:
            err(w, f"unknown kind {r['kind']!r}")
            continue
        state = loc(r["state_lgd"], w)
        c = session.scalar(
            select(Constituency).where(Constituency.kind == kind, Constituency.state_id == state, Constituency.code == r["code"])
        )
        if c is None:
            c = Constituency(
                kind=kind,
                state_id=state,
                code=r["code"],
                name=r["name"],
                delimitation_year=int(r["delimitation_year"] or 0) or None,
            )
            session.add(c)
            session.flush()
            rep.created += 1
        else:
            rep.unchanged += 1
        for code in filter(None, r["location_lgds"].split(";")):
            lid = loc(code.strip(), w)
            if lid and session.get(ConstituencyLocation, (c.id, lid)) is None:
                session.add(
                    ConstituencyLocation(
                        constituency_id=c.id, location_id=lid, is_partial=r["partial"].lower() in {"y", "yes", "true", "1"}
                    )
                )

    deps: dict[str, Department] = {}
    for i, r in _rows(folder / "departments.csv"):
        w = f"departments.csv:{i}"
        try:
            level = OfficeLevel(r["level"])
        except ValueError:
            err(w, f"unknown level {r['level']!r}")
            continue
        state = loc(r["state_lgd"], w)
        d = session.scalar(select(Department).where(Department.name == r["name"], Department.state_id == state))
        if d is None:
            d = Department(
                name=r["name"], level=level, state_id=state, website=_url(r["website"]), source_url=_url(r["source_url"])
            )
            session.add(d)
            session.flush()
            rep.created += 1
        else:
            rep.unchanged += 1
        deps[r["name"]] = d
        for code in filter(None, r["jurisdiction_lgds"].split(";")):
            lid = loc(code.strip(), w)
            if lid and session.get(DepartmentJurisdiction, (d.id, lid)) is None:
                session.add(DepartmentJurisdiction(department_id=d.id, location_id=lid))

    def find_office(title: str, area: str, w: str) -> Office | None:
        cands = list(session.scalars(select(Office).where(Office.title == title)))
        if area:
            lid = locs.get(area)
            cands = [
                o
                for o in cands
                if o.location_id == lid or (o.constituency_id and session.get(Constituency, o.constituency_id).code == area)
            ]
        if len(cands) != 1:
            err(w, f"office {title!r} {'is ambiguous (add office_area)' if cands else 'not found'}")
            return None
        return cands[0]

    for i, r in _rows(folder / "offices.csv"):
        w = f"offices.csv:{i}"
        try:
            kind, level = OfficeKind(r["kind"]), OfficeLevel(r["level"])
        except ValueError:
            err(w, "unknown kind or level")
            continue
        lid = loc(r["location_lgd"], w)
        cid = None
        if r["constituency_code"]:
            state = loc(r["constituency_state_lgd"], w)
            try:
                ck = ConstituencyKind(r["constituency_kind"])
            except ValueError:
                err(w, "unknown constituency_kind")
                continue
            con = session.scalar(
                select(Constituency).where(
                    Constituency.kind == ck, Constituency.state_id == state, Constituency.code == r["constituency_code"]
                )
            )
            if con is None:
                err(w, "constituency not found (import constituencies.csv first)")
                continue
            cid = con.id
        dep = deps.get(r["department"]) or (
            session.scalar(select(Department).where(Department.name == r["department"])) if r["department"] else None
        )
        if r["department"] and dep is None:
            err(w, f"unknown department {r['department']!r}")
            continue
        if not (lid or cid or dep):
            err(w, "an office needs a location, constituency or department")
            continue
        src = _url(r["responsibilities_source_url"]) if r["responsibilities_source_url"] else None
        if r["responsibilities"] and not src:
            err(w, "responsibilities need a responsibilities_source_url")
            continue
        o = session.scalar(
            select(Office).where(
                Office.title == r["title"],
                Office.location_id == lid,
                Office.constituency_id == cid,
                Office.department_id == (dep.id if dep else None),
            )
        )
        if o is None:
            session.add(
                Office(
                    title=r["title"],
                    kind=kind,
                    level=level,
                    location_id=lid,
                    constituency_id=cid,
                    department_id=dep.id if dep else None,
                    responsibilities=r["responsibilities"] or None,
                    responsibilities_source_url=src,
                )
            )
            session.flush()
            rep.created += 1
        else:
            rep.unchanged += 1

    for i, r in _rows(folder / "holders.csv"):
        w = f"holders.csv:{i}"
        src, start, end = _url(r["source_url"]), _date(r["term_start"]), _date(r["term_end"])
        if not src:
            err(w, "source_url is required (http/https)")
            continue
        if start is None or (r["term_end"] and end is None) or (end and end < start):
            err(w, "term_start is required and dates must be YYYY-MM-DD with term_end after term_start")
            continue
        if not r["full_name"]:
            err(w, "full_name is required")
            continue
        o = find_office(r["office_title"], r["office_area"], w)
        if o is None:
            continue
        if session.scalar(
            select(OfficeHolder.id).where(
                OfficeHolder.office_id == o.id, OfficeHolder.full_name == r["full_name"], OfficeHolder.term_start == start
            )
        ):
            rep.unchanged += 1
            continue
        contact = {k: r[k] for k in ("email", "phone", "website") if r.get(k)}
        session.add(
            OfficeHolder(
                office_id=o.id,
                full_name=r["full_name"],
                party=r["party"] or None,
                term_start=start,
                term_end=end,
                source_url=src,
                official_contact=contact or None,
                photo_url=_url(r["photo_url"]) if r.get("photo_url") else None,
            )
        )
        rep.created += 1

    for i, r in _rows(folder / "routing.csv"):
        w = f"routing.csv:{i}"
        try:
            cat = IssueCategory(r["category"])
        except ValueError:
            err(w, f"unknown category {r['category']!r}")
            continue
        lid = loc(r["location_lgd"], w)
        src = _url(r["source_url"])
        if lid is None or not src:
            err(w, "location_lgd and an http(s) source_url are required")
            continue
        o = find_office(r["office_title"], r["office_area"], w) if r["office_title"] else None
        dep = deps.get(r["department"]) or (
            session.scalar(select(Department).where(Department.name == r["department"])) if r["department"] else None
        )
        if (r["office_title"] and o is None) or (r["department"] and dep is None) or not (o or dep):
            err(w, "routing needs an existing office or department")
            continue
        exists = session.scalar(
            select(CategoryRouting.id).where(
                CategoryRouting.category == cat,
                CategoryRouting.location_id == lid,
                CategoryRouting.office_id == (o.id if o else None),
                CategoryRouting.department_id == (dep.id if dep else None),
            )
        )
        if exists:
            rep.unchanged += 1
        else:
            session.add(
                CategoryRouting(
                    category=cat,
                    location_id=lid,
                    office_id=o.id if o else None,
                    department_id=dep.id if dep else None,
                    source_url=src,
                )
            )
            rep.created += 1

    session.flush()
    if rep.errors or dry_run:
        session.rollback()
        if rep.errors:
            rep.created = 0  # nothing was written
    else:
        session.commit()
    return rep
