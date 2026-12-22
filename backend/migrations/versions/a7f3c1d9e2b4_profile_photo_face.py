"""profile photo face: profiles.photo_status, photo_vector, photo_model

Revision ID: a7f3c1d9e2b4
Revises: e5a7c2b9d104
Create Date: 2026-10-03 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7f3c1d9e2b4'
down_revision: Union[str, Sequence[str], None] = 'e5a7c2b9d104'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Plain ADD COLUMNs: no table rebuild, so existing profiles (and what references them) are untouched.
    op.add_column('profiles', sa.Column('photo_status', sa.String(length=20), nullable=True))
    op.add_column('profiles', sa.Column('photo_vector', sa.LargeBinary(), nullable=True))
    op.add_column('profiles', sa.Column('photo_model', sa.String(length=100), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('profiles', 'photo_model')
    op.drop_column('profiles', 'photo_vector')
    op.drop_column('profiles', 'photo_status')
