"""Idempotent import of the India administrative hierarchy.

Input is a normalised CSV (one file or a directory of files, all with this header):

    level,lgd_code,parent_level,parent_lgd_code,name_en,name_hi,local_label

`level` and `parent_level` are values of LocationLevel. LGD (lgdirectory.gov.in) exports one file per level with different
column names; map them to this shape once per state (the mapping is the only state-specific step, because states differ in
which levels exist and what they are called). The country row has an empty parent. Re-running the import updates names
and never duplicates rows. Boundaries are loaded separately from GeoJSON.
"""

import csv
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import Location
from app.db.models.enums import LocationLevel
from app.modules.geography.service import LEVEL_RANK

HEADER = ["level", "lgd_code", "parent_level", "parent_lgd_code", "name_en", "name_hi", "local_label"]


class ImportError_(Exception):  # noqa: N801
    pass


@dataclass
class Report:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    errors: list[str] = field(default_factory=list)


def _read_rows(path: Path) -> list[dict[str, str]]:
    files = sorted(path.glob("*.csv")) if path.is_dir() else [path]
    rows: list[dict[str, str]] = []
    for f in files:
        with f.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None or [h.strip() for h in reader.fieldnames] != HEADER:
                raise ImportError_(f"{f.name}: header must be exactly {','.join(HEADER)}")
            for i, row in enumerate(reader, start=2):
                row = {k: (v or "").strip() for k, v in row.items()}
                row["_src"] = f"{f.name}:{i}"
                rows.append(row)
    return rows


def import_hierarchy(session: Session, path: Path, *, dry_run: bool = False) -> Report:
    report = Report()
    rows = _read_rows(path)
    parsed = []
    for r in rows:
        try:
            level = LocationLevel(r["level"])
            plevel = LocationLevel(r["parent_level"]) if r["parent_level"] else None
        except ValueError:
            report.errors.append(f"{r['_src']}: unknown level {r['level']!r} / {r['parent_level']!r}")
            continue
        if not r["lgd_code"] or not r["name_en"]:
            report.errors.append(f"{r['_src']}: lgd_code and name_en are required")
            continue
        if (plevel is None) != (level == LocationLevel.country):
            report.errors.append(f"{r['_src']}: only the country row may have no parent")
            continue
        if plevel is not None and LEVEL_RANK[plevel] >= LEVEL_RANK[level]:
            report.errors.append(f"{r['_src']}: a {level.value} cannot sit under a {plevel.value}")
            continue
        parsed.append((level, plevel, r))
    if report.errors:
        return report

    # Parents before children, so every parent exists (and has a path) when its child is processed.
    parsed.sort(key=lambda t: (LEVEL_RANK[t[0]], t[2]["lgd_code"]))
    cache: dict[tuple[LocationLevel, str], Location] = {}

    def find(level: LocationLevel, code: str) -> Location | None:
        key = (level, code)
        if key not in cache:
            loc = session.execute(select(Location).where(Location.level == level, Location.lgd_code == code)).scalar_one_or_none()
            if loc:
                cache[key] = loc
        return cache.get(key)

    for level, plevel, r in parsed:
        parent = None
        if plevel is not None:
            parent = find(plevel, r["parent_lgd_code"])
            if parent is None:
                report.errors.append(f"{r['_src']}: parent {plevel.value} {r['parent_lgd_code']!r} not found")
                continue
        existing = find(level, r["lgd_code"])
        values = {"name_en": r["name_en"], "name_hi": r["name_hi"] or None, "local_label": r["local_label"] or None}
        if existing:
            changed = any(getattr(existing, k) != v for k, v in values.items()) or (parent and existing.parent_id != parent.id)
            if changed:
                for k, v in values.items():
                    setattr(existing, k, v)
                report.updated += 1
            else:
                report.unchanged += 1
            continue
        loc = Location(id=uuid.uuid4(), level=level, lgd_code=r["lgd_code"], parent_id=parent.id if parent else None, **values)
        # ancestor ids: inherit from parent, then set own
        for col in ("state_id", "district_id", "block_id"):
            setattr(loc, col, getattr(parent, col) if parent else None)
        own = {LocationLevel.state: "state_id", LocationLevel.district: "district_id", LocationLevel.block: "block_id"}.get(level)
        if own:
            setattr(loc, own, loc.id)
        session.add(loc)
        session.flush()
        parent_path = (
            session.execute(text("select path::text from locations where id = :i"), {"i": parent.id}).scalar_one()
            if parent
            else None
        )
        label = loc.id.hex
        session.execute(
            text("update locations set path = cast(:p as ltree) where id = :i"),
            {"p": f"{parent_path}.{label}" if parent_path else label, "i": loc.id},
        )
        cache[(level, r["lgd_code"])] = loc
        report.created += 1

    if report.errors or dry_run:
        session.rollback()
    else:
        session.commit()
    return report


def import_boundaries(session: Session, geojson_path: Path, level: LocationLevel, match_property: str = "lgd_code") -> Report:
    """Attach polygons from a GeoJSON FeatureCollection (EPSG:4326) to existing locations of one level."""
    report = Report()
    data = json.loads(geojson_path.read_text(encoding="utf-8"))
    for i, feat in enumerate(data.get("features", [])):
        code = str((feat.get("properties") or {}).get(match_property, "")).strip()
        loc = (
            session.execute(select(Location).where(Location.level == level, Location.lgd_code == code)).scalar_one_or_none()
            if code
            else None
        )
        if loc is None:
            report.errors.append(f"feature {i}: no {level.value} with {match_property}={code!r}")
            continue
        session.execute(
            text(
                "update locations set geom = ST_Multi(ST_SetSRID(ST_MakeValid(ST_GeomFromGeoJSON(:g)), 4326)), "
                "centroid = ST_PointOnSurface(ST_SetSRID(ST_MakeValid(ST_GeomFromGeoJSON(:g)), 4326)) where id = :i"
            ),
            {"g": json.dumps(feat["geometry"]), "i": loc.id},
        )
        report.updated += 1
    session.commit()
    return report
