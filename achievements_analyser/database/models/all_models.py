"""All tables of the application in one MetaData.

Every model module registers its tables in `Base.metadata` only when it is imported. Code that needs all tables
(Alembic autogenerate, the migration test) takes `ALL_METADATA` from here, so no table is missing by accident.
A new model module is imported here.
"""

from typing import Final

from sqlalchemy import MetaData

from achievements_analyser.database.models import (
    account_models,
    available_since_models,
    game_models,
    group_models,
    sync_models,
    user_models,
)
from achievements_analyser.database.models.orm_base import Base

ALL_METADATA: Final[MetaData] = Base.metadata

# Imported for their side effect of registering tables; listed so the imports count as used
_MODEL_MODULES: Final = (account_models, available_since_models, game_models, group_models, sync_models, user_models)
