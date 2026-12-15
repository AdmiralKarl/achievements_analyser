"""add web_user_linked_account

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-27 22:30:19.423771

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('web_user_linked_account',
    sa.Column('web_user_id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('is_main', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('linked_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['player_account.id'], name=op.f('fk_web_user_linked_account_account_id_player_account'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['web_user_id'], ['web_user.id'], name=op.f('fk_web_user_linked_account_web_user_id_web_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('web_user_id', 'account_id', name=op.f('pk_web_user_linked_account'))
    )
    op.create_index(op.f('ix_web_user_linked_account_account_id'), 'web_user_linked_account', ['account_id'], unique=False)
    op.create_index('ix_web_user_linked_account_main', 'web_user_linked_account', ['web_user_id'], unique=True, postgresql_where=sa.text('is_main'))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_web_user_linked_account_main', table_name='web_user_linked_account', postgresql_where=sa.text('is_main'))
    op.drop_index(op.f('ix_web_user_linked_account_account_id'), table_name='web_user_linked_account')
    op.drop_table('web_user_linked_account')
