"""email replies

Revision ID: a7c2e81f5b36
Revises: d83f0b6e5a14
Create Date: 2026-12-26 00:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c2e81f5b36'
down_revision: Union[str, Sequence[str], None] = 'd83f0b6e5a14'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('outbox', sa.Column('thread_id', sa.String(length=128), nullable=True))
    op.add_column('outbox', sa.Column('replies_checked_at', sa.DateTime(), nullable=True))
    # Gmail names a conversation after its first message, so emails sent before this can be followed too.
    op.execute("UPDATE outbox SET thread_id = provider_message_id WHERE status = 'sent' AND provider_message_id NOT LIKE 'fake%'")
    op.create_table(
        'received_emails',
        sa.Column('case_id', sa.String(length=32), nullable=False),
        sa.Column('message_id', sa.String(length=128), nullable=False),
        sa.Column('received_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['case_id'], ['cases.id']),
        sa.PrimaryKeyConstraint('case_id', 'message_id'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('received_emails')
    op.drop_column('outbox', 'replies_checked_at')
    op.drop_column('outbox', 'thread_id')
