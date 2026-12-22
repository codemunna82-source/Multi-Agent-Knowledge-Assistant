import enum
from typing import TypeVar

from sqlalchemy import Enum
from sqlalchemy.types import UserDefinedType

E = TypeVar("E", bound=enum.Enum)


def enum_type(cls: type[E], name: str) -> Enum:
    """VARCHAR + CHECK constraint enum, values (not names) persisted."""
    return Enum(
        cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=40,
        values_callable=lambda c: [m.value for m in c],
        validate_strings=True,
    )


class Ltree(UserDefinedType):
    """PostgreSQL ltree; used for fast subtree queries on the location hierarchy."""

    cache_ok = True

    def get_col_spec(self, **kw) -> str:
        return "LTREE"
