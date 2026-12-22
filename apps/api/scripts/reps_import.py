"""Usage: python -m scripts.reps_import FOLDER [--dry-run]

See app/modules/representatives/importer.py for the file formats. Rows without a source URL are rejected.
Nothing is written if any row has an error. Imported holders are unverified until a reviewer verifies them.
"""

import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.representatives.importer import import_directory


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    with Session(create_engine(get_settings().sync_database_url)) as s:
        r = import_directory(s, a.folder, dry_run=a.dry_run)
    for e in r.errors:
        print("error:", e, file=sys.stderr)
    print(f"created={r.created} unchanged={r.unchanged} errors={len(r.errors)}{' (dry run)' if a.dry_run else ''}")
    return 2 if r.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
