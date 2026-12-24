"""How much space the database takes."""

from typing import Final

from sqlalchemy import text
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.queue_dto import DatabaseSize, TableSize


class DatabaseSizeRepository:
    # reltuples is an estimate, kept by VACUUM and ANALYZE: counting would read every table. -1: neither ran yet
    TABLES: Final = text("""
        SELECT relname, pg_total_relation_size(oid) AS total_bytes, CAST(NULLIF(reltuples, -1) AS bigint) AS estimated_rows
        FROM pg_class
        WHERE relkind = 'r' AND relnamespace = CAST(current_schema() AS regnamespace)
        ORDER BY total_bytes DESC, relname
    """)

    def __init__(self, session: Session) -> None:
        self._session = session

    def database_size(self) -> DatabaseSize:
        total_bytes = self._session.execute(text("SELECT pg_database_size(current_database())")).scalar_one()
        tables = [
            TableSize(name=row.relname, total_bytes=row.total_bytes, estimated_rows=row.estimated_rows)
            for row in self._session.execute(self.TABLES)
        ]
        return DatabaseSize(total_bytes=total_bytes, tables=tables)
