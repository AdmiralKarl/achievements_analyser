"""The models against the migrations, in a real PostgreSQL test container (see conftest.py). Needs Docker."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.orm import Session

from achievements_analyser.database.models.all_models import ALL_METADATA

pytestmark = pytest.mark.db


def test_migrations_match_models(session: Session):
    """Fails if a model was changed without a matching migration (like `alembic check`)."""
    differences = compare_metadata(MigrationContext.configure(session.connection()), ALL_METADATA)
    assert differences == []
