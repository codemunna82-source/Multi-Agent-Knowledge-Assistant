"""Usage:
python -m scripts.lgd_import hierarchy PATH [--dry-run]
python -m scripts.lgd_import boundaries FILE.geojson --level district [--match lgd_code]
"""

import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.enums import LocationLevel
from app.modules.geography.importer import ImportError_, import_boundaries, import_hierarchy


def main() -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("hierarchy")
    h.add_argument("path", type=Path)
    h.add_argument("--dry-run", action="store_true")
    b = sub.add_parser("boundaries")
    b.add_argument("file", type=Path)
    b.add_argument("--level", required=True, choices=[lv.value for lv in LocationLevel])
    b.add_argument("--match", default="lgd_code")
    args = p.parse_args()

    engine = create_engine(get_settings().sync_database_url)
    with Session(engine) as session:
        try:
            report = (
                import_hierarchy(session, args.path, dry_run=args.dry_run)
                if args.cmd == "hierarchy"
                else import_boundaries(session, args.file, LocationLevel(args.level), args.match)
            )
        except (ImportError_, FileNotFoundError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    print(f"created={report.created} updated={report.updated} unchanged={report.unchanged}")
    for e in report.errors:
        print(f"  ! {e}", file=sys.stderr)
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
