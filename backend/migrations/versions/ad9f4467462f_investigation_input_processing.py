"""investigation input processing: input status, processed_at, canonical unique usernames

Revision ID: ad9f4467462f
Revises: 96261821cd18
Create Date: 2026-10-02 22:38:44.707770

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ad9f4467462f'
down_revision: Union[str, Sequence[str], None] = '96261821cd18'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INPUT_STATUS = sa.Enum('PENDING', 'READY', name='input_status', native_enum=False, create_constraint=False, length=32)


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('investigation_inputs', schema=None) as batch_op:
        batch_op.add_column(sa.Column('status', INPUT_STATUS, server_default='PENDING', nullable=False))
        batch_op.add_column(sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_check_constraint(op.f('ck_investigation_inputs_input_status'), "status IN ('PENDING', 'READY')")

    # Usernames are now stored in canonical lower-case form. Phase 3 already rejected case-insensitive
    # duplicates within an investigation, so this cannot create collisions for the unique index below.
    op.execute("UPDATE investigation_inputs SET input_value = lower(input_value) WHERE input_type = 'USERNAME'")

    with op.batch_alter_table('investigation_inputs', schema=None) as batch_op:
        batch_op.create_index(
            'uq_investigation_inputs_username',
            ['investigation_id', 'input_value'],
            unique=True,
            sqlite_where=sa.text("input_type = 'USERNAME'"),
        )


def downgrade() -> None:
    """Downgrade schema. (The original letter case of usernames is not restored.)"""
    with op.batch_alter_table('investigation_inputs', schema=None) as batch_op:
        batch_op.drop_index('uq_investigation_inputs_username', sqlite_where=sa.text("input_type = 'USERNAME'"))
        batch_op.drop_constraint(op.f('ck_investigation_inputs_input_status'), type_='check')
        batch_op.drop_column('processed_at')
        batch_op.drop_column('status')
