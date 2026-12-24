"""people and workspaces

Revision ID: a41c07d9e2b6
Revises: 0818947210e8
Create Date: 2026-12-24 18:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a41c07d9e2b6'
down_revision: Union[str, Sequence[str], None] = '0818947210e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Copied, not imported: a migration must keep doing what it did when it was written.
DEV_USER_ID = "dev-user"
DEV_WORKSPACE_ID = f"ws_{DEV_USER_ID}"


def upgrade() -> None:
    """Upgrade schema."""
    users = op.create_table('users',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    workspaces = op.create_table('workspaces',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    members = op.create_table('workspace_members',
    sa.Column('workspace_id', sa.String(length=64), nullable=False),
    sa.Column('user_id', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ),
    sa.PrimaryKeyConstraint('workspace_id', 'user_id')
    )
    op.create_index(op.f('ix_workspace_members_user_id'), 'workspace_members', ['user_id'], unique=False)

    # The one user from before there was a login, who owns every case so far.
    now = sa.func.now()
    op.execute(users.insert().values(id=DEV_USER_ID, email="", name="", created_at=now))
    op.execute(workspaces.insert().values(id=DEV_WORKSPACE_ID, name="Personal", created_at=now))
    op.execute(members.insert().values(workspace_id=DEV_WORKSPACE_ID, user_id=DEV_USER_ID))

    with op.batch_alter_table('cases', schema=None) as batch_op:
        batch_op.add_column(sa.Column('workspace_id', sa.String(length=64), nullable=True))
    op.execute(sa.text("UPDATE cases SET workspace_id = :id").bindparams(id=DEV_WORKSPACE_ID))
    with op.batch_alter_table('cases', schema=None) as batch_op:
        batch_op.alter_column('workspace_id', existing_type=sa.String(length=64), nullable=False)
        batch_op.create_index(batch_op.f('ix_cases_workspace_id'), ['workspace_id'], unique=False)
        batch_op.create_foreign_key('fk_cases_workspace', 'workspaces', ['workspace_id'], ['id'])

    with op.batch_alter_table('case_inbox', schema=None) as batch_op:
        batch_op.add_column(sa.Column('author_id', sa.String(length=64), nullable=True))
        batch_op.create_index('ix_case_inbox_author', ['author_id', 'created_at'], unique=False)
        batch_op.create_foreign_key('fk_case_inbox_author', 'users', ['author_id'], ['id'])

    with op.batch_alter_table('approvals', schema=None) as batch_op:
        batch_op.add_column(sa.Column('decided_by', sa.String(length=64), nullable=True))
        batch_op.create_foreign_key('fk_approvals_decided_by', 'users', ['decided_by'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('approvals', schema=None) as batch_op:
        batch_op.drop_constraint('fk_approvals_decided_by', type_='foreignkey')
        batch_op.drop_column('decided_by')

    with op.batch_alter_table('case_inbox', schema=None) as batch_op:
        batch_op.drop_constraint('fk_case_inbox_author', type_='foreignkey')
        batch_op.drop_index('ix_case_inbox_author')
        batch_op.drop_column('author_id')

    with op.batch_alter_table('cases', schema=None) as batch_op:
        batch_op.drop_constraint('fk_cases_workspace', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_cases_workspace_id'))
        batch_op.drop_column('workspace_id')

    op.drop_table('workspace_members')
    op.drop_table('workspaces')
    op.drop_table('users')
