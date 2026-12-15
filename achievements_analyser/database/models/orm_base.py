"""The declarative base of all models, and the PostgreSQL ENUM types."""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from sqlalchemy import Enum, MetaData
from sqlalchemy.orm import DeclarativeBase

# Fixed constraint names, so Alembic migrations can find constraints again when altering them.
# MappingProxyType makes it read-only at runtime, Final protects the name itself.
NAMING_CONVENTION: Final[Mapping[str, str]] = MappingProxyType({
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
})


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def enum_type(enum: type[StrEnum], name: str) -> Enum:
    """PostgreSQL ENUM type that stores the values ("english"), not the member names ("ENGLISH")."""
    return Enum(enum, name=name, values_callable=lambda members: [member.value for member in members])
