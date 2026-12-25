"""edited playbooks

Revision ID: c3e8b15f7a90
Revises: a41c07d9e2b6
Create Date: 2026-12-24 19:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3e8b15f7a90'
down_revision: Union[str, Sequence[str], None] = 'a41c07d9e2b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('edited_playbooks',
    sa.Column('workspace_id', sa.String(length=64), nullable=False),
    sa.Column('case_type', sa.String(length=64), nullable=False),
    sa.Column('instructions', sa.Text(), nullable=False),
    sa.Column('default_version', sa.String(length=64), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ),
    sa.PrimaryKeyConstraint('workspace_id', 'case_type')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('edited_playbooks')
