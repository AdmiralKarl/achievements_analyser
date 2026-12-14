"""All tables of the application in one MetaData.

Every model module registers its tables in `Base.metadata` only when it is imported. Code that needs all tables
(Alembic autogenerate, the migration test) takes `ALL_METADATA` from here, so no table is missing by accident.
A new model module is imported here.
"""

from typing import Final

from sqlalchemy import MetaData

from achievements_analyser.database.models import game_models, group_models, sync_models, user_models

ALL_METADATA: Final[MetaData] = game_models.Base.metadata

# Imported for their side effect of registering tables; listed so the imports count as used
_MODEL_MODULES: Final = (game_models, group_models, sync_models, user_models)
