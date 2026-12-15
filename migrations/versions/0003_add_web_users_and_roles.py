"""add web users and roles

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-23 15:34:16.100049

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    role = op.create_table('role',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('description', sa.String(), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_role')),
    sa.UniqueConstraint('name', name=op.f('uq_role_name'))
    )
    op.create_table('web_user',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=32), nullable=False),
    sa.Column('password', sa.String(), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('fs_uniquifier', sa.String(length=64), nullable=False),
    sa.Column('failed_login_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_web_user')),
    sa.UniqueConstraint('fs_uniquifier', name=op.f('uq_web_user_fs_uniquifier'))
    )
    op.create_index('ix_web_user_username_lower', 'web_user', [sa.literal_column('lower(username)')], unique=True)
    op.create_table('web_user_role',
    sa.Column('web_user_id', sa.Integer(), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['role_id'], ['role.id'], name=op.f('fk_web_user_role_role_id_role'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['web_user_id'], ['web_user.id'], name=op.f('fk_web_user_role_web_user_id_web_user'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('web_user_id', 'role_id', name=op.f('pk_web_user_role'))
    )
    # Roles the code checks are created here, never by hand (docs/conventions.md §11, RoleName in user_models.py).
    # The name is written out instead of importing RoleName: a migration must keep doing exactly this,
    # even after the enum changes.
    op.bulk_insert(role, [{'name': 'admin', 'description': 'Manages users'}])


def downgrade() -> None:
    """Downgrade schema."""
    # The admin row needs no DELETE of its own, dropping the table removes it
    op.drop_table('web_user_role')
    op.drop_index('ix_web_user_username_lower', table_name='web_user')
    op.drop_table('web_user')
    op.drop_table('role')
