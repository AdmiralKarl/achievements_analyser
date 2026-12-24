"""The size of the database, read as the role of the web app."""

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.queue_dto import DatabaseSize
from achievements_analyser.database.models.all_models import ALL_METADATA
from achievements_analyser.database.repositories.database_size_repository import DatabaseSizeRepository

pytestmark = pytest.mark.db


def _size_for_the_web_app(session: Session) -> DatabaseSize:
    # Ends with the test's transaction
    session.execute(text("SET LOCAL ROLE app_web"))
    return DatabaseSizeRepository(session).database_size()


def test_every_table_is_listed_the_largest_first(session: Session) -> None:
    size = _size_for_the_web_app(session)

    assert {table.name for table in size.tables} == ALL_METADATA.tables.keys() | {"alembic_version"}
    sizes = [table.total_bytes for table in size.tables]
    assert sizes == sorted(sizes, reverse=True)
    assert 0 < sum(sizes) < size.total_bytes


def test_the_size_of_a_table_includes_its_indexes(session: Session) -> None:
    session.execute(text("CREATE TABLE plain AS SELECT id FROM generate_series(1, 1000) AS id"))
    session.execute(text("CREATE TABLE indexed AS SELECT id FROM plain"))
    session.execute(text("CREATE INDEX ON indexed (id)"))

    sizes = {table.name: table.total_bytes for table in _size_for_the_web_app(session).tables}

    assert sizes["indexed"] > sizes["plain"] > 0


def test_a_table_has_an_estimate_only_once_it_was_analysed(session: Session) -> None:
    session.execute(text("CREATE TABLE analysed AS SELECT id FROM generate_series(1, 1000) AS id"))
    session.execute(text("CREATE TABLE never_analysed AS SELECT id FROM analysed"))
    session.execute(text("ANALYZE analysed"))

    rows = {table.name: table.estimated_rows for table in _size_for_the_web_app(session).tables}

    assert (rows["analysed"], rows["never_analysed"]) == (1000, None)
