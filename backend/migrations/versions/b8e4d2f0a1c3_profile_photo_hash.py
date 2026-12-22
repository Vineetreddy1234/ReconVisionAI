"""profile photo hash: profiles.photo_hash for same-picture matching

Revision ID: b8e4d2f0a1c3
Revises: f7c3a1d2e8b5
Create Date: 2026-10-03 13:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8e4d2f0a1c3'
down_revision: Union[str, Sequence[str], None] = 'f7c3a1d2e8b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('profiles', sa.Column('photo_hash', sa.String(length=32), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('profiles', 'photo_hash')
