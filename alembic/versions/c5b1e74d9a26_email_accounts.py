"""email accounts

Revision ID: c5b1e74d9a26
Revises: b6f94d1c8e27
Create Date: 2026-12-26 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c5b1e74d9a26'
down_revision: Union[str, Sequence[str], None] = 'b6f94d1c8e27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'connected_emails',
        sa.Column('account_id', sa.String(length=64), nullable=False),
        sa.Column('owner_id', sa.String(length=64), nullable=False),
        sa.Column('connector', sa.String(length=32), nullable=False),
        sa.Column('address', sa.String(length=320), nullable=False),
        sa.Column('is_default', sa.Boolean(), nullable=False),
        sa.Column('connected_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id']),
        sa.PrimaryKeyConstraint('account_id'),
    )
    op.create_index(op.f('ix_connected_emails_owner_id'), 'connected_emails', ['owner_id'])
    op.add_column('approvals', sa.Column('from_address', sa.String(length=320), nullable=True))
    op.add_column('outbox', sa.Column('from_address', sa.String(length=320), nullable=True))
    op.add_column('findings', sa.Column('mailbox', sa.String(length=320), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('findings', 'mailbox')
    op.drop_column('outbox', 'from_address')
    op.drop_column('approvals', 'from_address')
    op.drop_index(op.f('ix_connected_emails_owner_id'), table_name='connected_emails')
    op.drop_table('connected_emails')
