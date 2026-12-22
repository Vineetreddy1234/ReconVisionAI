"""timeline events: controlled event types, idempotency key, FK entity references, details

Revision ID: c3d1f0a9e7b2
Revises: 5b9a04794181
Create Date: 2026-10-03

The Phase 2 `timeline_events` table was never written by application code. It is rebuilt so every
event references a real record (one nullable FK per kind, ON DELETE CASCADE), carries a unique
`event_key` per investigation (idempotent synchronization) and uses the Phase 9 event types. Both
directions refuse to run if the table contains rows.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d1f0a9e7b2'
down_revision: Union[str, Sequence[str], None] = '5b9a04794181'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EVENT_TYPES = (
    'INVESTIGATION_CREATED', 'USERNAME_ADDED', 'INPUT_PROCESSED', 'PROFILE_DISCOVERED', 'IMAGE_UPLOADED',
    'IMAGE_PROCESSED', 'FACE_DETECTED', 'EMBEDDING_GENERATED', 'SIMILARITY_SEARCHED', 'SIMILARITY_RESULT_CREATED',
    'EVIDENCE_CREATED', 'EVIDENCE_REVIEWED', 'CORRELATION_CREATED', 'CORRELATION_REVIEWED',
)
PHASE2_TYPES = (
    'INVESTIGATION_CREATED', 'SEARCH_STARTED', 'PROFILE_DISCOVERED', 'IMAGE_ADDED', 'FACE_DETECTED',
    'SIMILARITY_COMPLETED', 'EVIDENCE_ADDED', 'REPORT_GENERATED',
)
ENTITIES = (
    ('input_id', 'investigation_inputs'),
    ('profile_id', 'profiles'),
    ('image_id', 'images'),
    ('face_id', 'faces'),
    ('similarity_result_id', 'similarity_results'),
    ('evidence_id', 'evidence'),
    ('correlation_id', 'correlations'),
)


def _enum(values: tuple[str, ...]) -> sa.Enum:
    return sa.Enum(*values, name='timeline_event_type', native_enum=False, create_constraint=False, length=32)


def _in(values: tuple[str, ...]) -> str:
    return f"event_type IN ({', '.join(repr(value) for value in values)})"


def _require_empty() -> None:
    count = op.get_bind().exec_driver_sql('SELECT count(*) FROM timeline_events').scalar()
    if count:
        raise RuntimeError(f'timeline_events has {count} row(s); refusing to rebuild it (export or delete them first)')


def _drop() -> None:
    with op.batch_alter_table('timeline_events', schema=None) as batch_op:
        for index in sa.inspect(op.get_bind()).get_indexes('timeline_events'):
            batch_op.drop_index(index['name'])
    op.drop_table('timeline_events')


def upgrade() -> None:
    """Upgrade schema."""
    _require_empty()
    _drop()
    op.create_table(
        'timeline_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('investigation_id', sa.Integer(), nullable=False),
        sa.Column('event_type', _enum(EVENT_TYPES), nullable=False),
        sa.Column('event_key', sa.String(length=200), nullable=False),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('details', sa.JSON(), nullable=True),
        *(sa.Column(column, sa.Integer(), nullable=True) for column, _ in ENTITIES),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint(_in(EVENT_TYPES), name=op.f('ck_timeline_events_timeline_event_type')),
        sa.CheckConstraint(
            ' + '.join(f'({column} IS NOT NULL)' for column, _ in ENTITIES) + ' <= 1',
            name=op.f('ck_timeline_events_at_most_one_entity'),
        ),
        sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_timeline_events_investigation_id_investigations'), ondelete='CASCADE'),
        *(
            sa.ForeignKeyConstraint([column], [f'{table}.id'], name=op.f(f'fk_timeline_events_{column}_{table}'), ondelete='CASCADE')
            for column, table in ENTITIES
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_timeline_events')),
        sa.UniqueConstraint('investigation_id', 'event_key', name=op.f('uq_timeline_events_investigation_id_event_key')),
    )
    with op.batch_alter_table('timeline_events', schema=None) as batch_op:
        batch_op.create_index('ix_timeline_events_investigation_time', ['investigation_id', 'occurred_at', 'id'], unique=False)
        batch_op.create_index('ix_timeline_events_investigation_type', ['investigation_id', 'event_type'], unique=False)


def downgrade() -> None:
    """Downgrade schema: restore the Phase 2 table (refuses if Phase 9 events exist)."""
    _require_empty()
    _drop()
    op.create_table('timeline_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=False),
    sa.Column('event_type', _enum(PHASE2_TYPES), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('event_time', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint(_in(PHASE2_TYPES), name=op.f('ck_timeline_events_timeline_event_type')),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_timeline_events_investigation_id_investigations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_timeline_events'))
    )
    with op.batch_alter_table('timeline_events', schema=None) as batch_op:
        batch_op.create_index('ix_timeline_events_investigation_time', ['investigation_id', 'event_time'], unique=False)
