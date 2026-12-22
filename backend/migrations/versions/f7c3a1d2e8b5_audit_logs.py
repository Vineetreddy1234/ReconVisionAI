"""audit_logs: append-only security/accountability trail

Revision ID: f7c3a1d2e8b5
Revises: a7f3c1d9e2b4
Create Date: 2026-10-03

New table only; nothing else changes. user_id and investigation_id are deliberately plain integers (no
foreign keys) so records survive account and investigation deletion. Two triggers make the table
append-only (UPDATE and DELETE abort). Downgrade drops the table and its triggers.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f7c3a1d2e8b5'
down_revision: Union[str, Sequence[str], None] = 'a7f3c1d9e2b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACTIONS = (
    'LOGIN_SUCCESS', 'LOGIN_FAILURE', 'TOKEN_FAILURE', 'TOKEN_EXPIRED', 'REGISTRATION_SUCCESS', 'REGISTRATION_FAILURE',
    'PASSWORD_CHANGED', 'PASSWORD_RESET', 'EMAIL_CHANGED', 'ACCOUNT_DELETED', 'INVESTIGATION_CREATED',
    'INVESTIGATION_UPDATED', 'INVESTIGATION_STATUS_CHANGED', 'INVESTIGATION_DELETED', 'USERNAME_ADDED', 'USERNAME_REMOVED',
    'INPUT_PROCESSED', 'DISCOVERY_COMPLETED', 'DISCOVERY_FAILED', 'PROFILE_VIEWED', 'IMAGE_UPLOADED', 'IMAGE_DELETED',
    'EMBEDDING_PROCESSING_COMPLETED', 'SIMILARITY_SEARCH_COMPLETED', 'CORRELATIONS_PROCESSED', 'EVIDENCE_REVIEWED',
    'CORRELATION_REVIEWED', 'TIMELINE_SYNCED', 'GRAPH_VIEWED', 'TIMELINE_VIEWED', 'REPORT_CREATED', 'REPORT_DOWNLOADED',
    'REPORT_DELETED',
)
RESULTS = ('SUCCESS', 'DENIED', 'FAILED')
TRIGGERS = (
    "CREATE TRIGGER IF NOT EXISTS audit_logs_no_update BEFORE UPDATE ON audit_logs "
    "BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS audit_logs_no_delete BEFORE DELETE ON audit_logs "
    "BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END",
)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('investigation_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.Enum(*ACTIONS, name='audit_action', native_enum=False, create_constraint=False, length=32), nullable=False),
        sa.Column('result', sa.Enum(*RESULTS, name='audit_result', native_enum=False, create_constraint=False, length=32), nullable=False),
        sa.Column('resource_type', sa.String(length=40), nullable=True),
        sa.Column('resource_id', sa.Integer(), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.String(length=300), nullable=True),
        sa.Column('details', sa.JSON(), nullable=True),
        sa.CheckConstraint(_in('action', ACTIONS), name=op.f('ck_audit_logs_audit_action')),
        sa.CheckConstraint(_in('result', RESULTS), name=op.f('ck_audit_logs_audit_result')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_logs')),
    )
    with op.batch_alter_table('audit_logs', schema=None) as batch_op:
        batch_op.create_index('ix_audit_logs_investigation_time', ['investigation_id', 'occurred_at', 'id'], unique=False)
        batch_op.create_index('ix_audit_logs_user_time', ['user_id', 'occurred_at'], unique=False)
    for statement in TRIGGERS:
        op.execute(statement)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute('DROP TRIGGER IF EXISTS audit_logs_no_update')
    op.execute('DROP TRIGGER IF EXISTS audit_logs_no_delete')
    with op.batch_alter_table('audit_logs', schema=None) as batch_op:
        batch_op.drop_index('ix_audit_logs_user_time')
        batch_op.drop_index('ix_audit_logs_investigation_time')
    op.drop_table('audit_logs')
