"""slack

Revision ID: d83f0b6e5a14
Revises: c4d17a9e3f52
Create Date: 2026-12-25 22:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd83f0b6e5a14'
down_revision: Union[str, Sequence[str], None] = 'c4d17a9e3f52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'slack_links',
        sa.Column('user_id', sa.String(length=64), nullable=False),
        sa.Column('team_id', sa.String(length=32), nullable=False),
        sa.Column('slack_user_id', sa.String(length=32), nullable=False),
        sa.Column('channel_id', sa.String(length=32), nullable=False),
        sa.Column('sealed_token', sa.Text(), nullable=False),
        sa.Column('linked_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('user_id'),
        sa.UniqueConstraint('team_id', 'slack_user_id', name='uq_slack_links_team_user'),
    )
    op.create_table(
        'slack_threads',
        sa.Column('case_id', sa.String(length=32), nullable=False),
        sa.Column('thread_ts', sa.String(length=32), nullable=True),
        sa.Column('posted_seq', sa.Integer(), nullable=False),
        sa.Column('asked_in', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['case_id'], ['cases.id']),
        sa.PrimaryKeyConstraint('case_id'),
    )
    op.create_index(op.f('ix_slack_threads_thread_ts'), 'slack_threads', ['thread_ts'])
    op.create_table(
        'slack_deliveries',
        sa.Column('event_id', sa.String(length=64), nullable=False),
        sa.Column('received_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('event_id'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('slack_deliveries')
    op.drop_table('slack_threads')
    op.drop_table('slack_links')
