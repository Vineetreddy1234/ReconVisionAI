"""osint discovery provenance: discovery_checks table, profile provenance + URL identity, FAILED inputs

Revision ID: 9f8c6d3ef220
Revises: ad9f4467462f
Create Date: 2026-10-02 23:04:23.739741

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9f8c6d3ef220'
down_revision: Union[str, Sequence[str], None] = 'ad9f4467462f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OUTCOMES = ('FOUND', 'NOT_FOUND', 'FAILED')
FAILURE_REASONS = (
    'TIMEOUT', 'NETWORK_ERROR', 'RATE_LIMITED', 'ACCESS_DENIED', 'SERVER_ERROR', 'UNEXPECTED_STATUS',
    'INVALID_RESPONSE', 'RESPONSE_TOO_LARGE', 'BLOCKED_DESTINATION', 'UNSUPPORTED_USERNAME', 'INTERNAL_ERROR',
)


def _enum(name: str, values: tuple[str, ...]) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=False, length=32)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'discovery_checks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('input_id', sa.Integer(), nullable=False),
        sa.Column('connector', sa.String(length=50), nullable=False),
        sa.Column('outcome', _enum('check_outcome', OUTCOMES), nullable=False),
        sa.Column('failure_reason', _enum('failure_reason', FAILURE_REASONS), nullable=True),
        sa.Column('duration_ms', sa.Integer(), nullable=False),
        sa.Column('checked_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_in('outcome', OUTCOMES), name=op.f('ck_discovery_checks_check_outcome')),
        sa.CheckConstraint(_in('failure_reason', FAILURE_REASONS), name=op.f('ck_discovery_checks_failure_reason')),
        sa.ForeignKeyConstraint(['input_id'], ['investigation_inputs.id'], name=op.f('fk_discovery_checks_input_id_investigation_inputs'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_discovery_checks')),
        sa.UniqueConstraint('input_id', 'connector', name=op.f('uq_discovery_checks_input_id_connector')),
    )

    # Profiles are now identified by their public URL within an investigation (several generic-site
    # connectors share the "Generic Website" source, so source + username is no longer unique).
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('input_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('connector', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.drop_constraint(op.f('uq_profiles_investigation_id_source_id_username'), type_='unique')
        batch_op.create_index(op.f('ix_profiles_input_id'), ['input_id'], unique=False)
        batch_op.create_unique_constraint(op.f('uq_profiles_investigation_id_profile_url'), ['investigation_id', 'profile_url'])
        batch_op.create_foreign_key(op.f('fk_profiles_input_id_investigation_inputs'), 'investigation_inputs', ['input_id'], ['id'], ondelete='CASCADE')

    with op.batch_alter_table('investigation_inputs', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_investigation_inputs_input_status'), type_='check')
        batch_op.create_check_constraint(op.f('ck_investigation_inputs_input_status'), "status IN ('PENDING', 'READY', 'FAILED')")


def downgrade() -> None:
    """Downgrade schema. Discovered profiles and check results are removed (their provenance columns go
    away), and FAILED inputs return to READY."""
    op.execute("UPDATE investigation_inputs SET status = 'READY' WHERE status = 'FAILED'")
    with op.batch_alter_table('investigation_inputs', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_investigation_inputs_input_status'), type_='check')
        batch_op.create_check_constraint(op.f('ck_investigation_inputs_input_status'), "status IN ('PENDING', 'READY')")

    op.execute("DELETE FROM profiles WHERE connector IS NOT NULL")
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('fk_profiles_input_id_investigation_inputs'), type_='foreignkey')
        batch_op.drop_constraint(op.f('uq_profiles_investigation_id_profile_url'), type_='unique')
        batch_op.drop_index(op.f('ix_profiles_input_id'))
        batch_op.create_unique_constraint(op.f('uq_profiles_investigation_id_source_id_username'), ['investigation_id', 'source_id', 'username'])
        batch_op.drop_column('last_seen_at')
        batch_op.drop_column('connector')
        batch_op.drop_column('input_id')

    op.drop_table('discovery_checks')
