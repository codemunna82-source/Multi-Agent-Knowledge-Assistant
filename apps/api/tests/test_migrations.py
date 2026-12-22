from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from geoalchemy2 import alembic_helpers

from app.db import models  # noqa: F401
from app.db.base import Base


def test_models_and_migrations_have_no_drift(engine):
    """Fails if someone edits a model without writing a migration."""
    with engine.connect() as conn:
        ctx = MigrationContext.configure(
            conn,
            opts={
                "compare_type": True,
                "include_object": lambda o, n, t, r, c: (
                    n not in {"spatial_ref_sys"} and alembic_helpers.include_object(o, n, t, r, c)
                ),
            },
        )
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], f"schema drift: {diff[:5]}"
