"""account area fields and profile pin

Revision ID: b7c9a1d3e5f6
Revises: 9626619dbf6a
Create Date: 2026-12-05 09:00:00.000000

Adds viewer account-area columns to users:
- date_of_birth (optional)
- mobile (optional, free-form, stored as given)
- profile_pin_hash (bcrypt hash of a 4-6 digit profile PIN; never stored raw)
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c9a1d3e5f6'
down_revision: Union[str, Sequence[str], None] = '9626619dbf6a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('date_of_birth', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('mobile', sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column('profile_pin_hash', sa.String(length=128), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('profile_pin_hash')
        batch_op.drop_column('mobile')
        batch_op.drop_column('date_of_birth')
