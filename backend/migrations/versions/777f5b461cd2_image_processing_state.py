"""image processing state: images.status, processing_error, processed_at

Revision ID: 777f5b461cd2
Revises: 9f8c6d3ef220
Create Date: 2026-10-02 23:49:48.281142

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '777f5b461cd2'
down_revision: Union[str, Sequence[str], None] = '9f8c6d3ef220'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


STATUSES = "status IN ('PENDING', 'PROCESSING', 'READY', 'FAILED')"


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('images', schema=None) as batch_op:
        batch_op.add_column(sa.Column('status', sa.Enum('PENDING', 'PROCESSING', 'READY', 'FAILED', name='image_status', native_enum=False, create_constraint=False, length=32), server_default='PENDING', nullable=False))
        batch_op.add_column(sa.Column('processing_error', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_check_constraint(op.f('ck_images_image_status'), STATUSES)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('images', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_images_image_status'), type_='check')
        batch_op.drop_column('processed_at')
        batch_op.drop_column('processing_error')
        batch_op.drop_column('status')
