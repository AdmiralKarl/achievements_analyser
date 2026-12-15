"""SyncRepository against a sync that changes the same rows at the same moment; without a database."""

from typing import Any, NoReturn, cast

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.core.stores import ChangedMeanwhileError
from achievements_analyser.database.repositories.sync_repository import SyncRepository


class _OwnerAddedMeanwhile:
    """As if a sync stored an owner while the games were deleted: owned_game refuses with RESTRICT."""

    def scalars(self, _statement: Any) -> NoReturn:
        raise IntegrityError("DELETE FROM game", None, Exception("violates foreign key constraint"))


def test_deleting_orphans_tells_that_a_sync_changed_them() -> None:
    repository = SyncRepository(cast(Session, _OwnerAddedMeanwhile()))

    with pytest.raises(ChangedMeanwhileError):
        repository.delete_unowned_games()
