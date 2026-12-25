"""case amount

Revision ID: f17b3c9d4e28
Revises: e5a90d2c6b13
Create Date: 2026-12-24 22:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f17b3c9d4e28'
down_revision: Union[str, Sequence[str], None] = 'e5a90d2c6b13'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('cases', sa.Column('amount_cents', sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('cases', 'amount_cents')
