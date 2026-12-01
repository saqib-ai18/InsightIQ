"""add_user_id_to_datasets

Revision ID: faa38b9edb10
Revises: 8e704e721fad
Create Date: 2026-12-01 14:48:12.104691

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'faa38b9edb10'
down_revision: Union[str, None] = '8e704e721fad'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Use batch mode for SQLite compatibility (no ALTER CONSTRAINT support)
    with op.batch_alter_table('datasets') as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.String(length=36), nullable=True))
        batch_op.create_foreign_key('fk_datasets_user_id_users', 'users', ['user_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('datasets') as batch_op:
        batch_op.drop_constraint('fk_datasets_user_id_users', type_='foreignkey')
        batch_op.drop_column('user_id')