"""add account groups

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-03 20:11:29.311851

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0011'
down_revision: Union[str, Sequence[str], None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('account_group',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('created_by', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['web_user.id'], name=op.f('fk_account_group_created_by_web_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_account_group'))
    )
    op.create_index('ix_account_group_name_lower', 'account_group', [sa.literal_column('lower(name)')], unique=True)
    op.create_table('account_group_member',
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['player_account.id'], name=op.f('fk_account_group_member_account_id_player_account'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['group_id'], ['account_group.id'], name=op.f('fk_account_group_member_group_id_account_group'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('group_id', 'account_id', name=op.f('pk_account_group_member'))
    )
    op.create_index(op.f('ix_account_group_member_account_id'), 'account_group_member', ['account_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_account_group_member_account_id'), table_name='account_group_member')
    op.drop_table('account_group_member')
    op.drop_index('ix_account_group_name_lower', table_name='account_group')
    op.drop_table('account_group')
