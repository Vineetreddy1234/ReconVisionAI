"""evidence and correlation engine: FK-referenced evidence with review state; evidence-to-evidence correlations

Revision ID: 5b9a04794181
Revises: 4e606d618532
Create Date: 2026-10-03

The Phase 2 `evidence` and `correlations` tables were never written by any application code. They are
rebuilt with real foreign keys (so references are validated and cascade), review state, and the
correlation types that the deterministic rules produce. To avoid silently losing hand-entered data,
both directions refuse to run if either table contains rows.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5b9a04794181'
down_revision: Union[str, Sequence[str], None] = '4e606d618532'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REVIEW = ('UNREVIEWED', 'ACCEPTED', 'DISMISSED')
EVIDENCE_TYPES = ('USERNAME', 'PROFILE', 'IMAGE', 'FACE', 'SIMILARITY_RESULT')
CORRELATION_TYPES = ('USERNAME_MATCH', 'VISUAL_SIMILARITY', 'SHARED_ATTRIBUTE', 'PROFILE_LINK')
SUBJECTS = (
    ('input_id', 'investigation_inputs'),
    ('profile_id', 'profiles'),
    ('image_id', 'images'),
    ('face_id', 'faces'),
    ('similarity_result_id', 'similarity_results'),
)


def _enum(name: str, values: tuple[str, ...]) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=False, length=32)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def _require_empty() -> None:
    connection = op.get_bind()
    for table in ('correlations', 'evidence'):
        count = connection.exec_driver_sql(f'SELECT count(*) FROM {table}').scalar()
        if count:
            raise RuntimeError(f'{table} has {count} row(s); refusing to rebuild it (export or delete them first)')


def upgrade() -> None:
    """Upgrade schema."""
    _require_empty()
    op.drop_table('correlations')
    op.drop_table('evidence')

    op.create_table(
        'evidence',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('investigation_id', sa.Integer(), nullable=False),
        sa.Column('evidence_type', _enum('evidence_type', EVIDENCE_TYPES), nullable=False),
        sa.Column('status', _enum('evidence_status', REVIEW), server_default='UNREVIEWED', nullable=False),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        *(sa.Column(column, sa.Integer(), nullable=True) for column, _ in SUBJECTS),
        sa.Column('source_id', sa.Integer(), nullable=True),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('url', sa.String(length=1000), nullable=True),
        sa.Column('sha256', sa.String(length=64), nullable=True),
        sa.Column('details', sa.JSON(), nullable=True),
        sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint(_in('evidence_type', EVIDENCE_TYPES), name=op.f('ck_evidence_evidence_type')),
        sa.CheckConstraint(_in('status', REVIEW), name=op.f('ck_evidence_evidence_status')),
        sa.CheckConstraint('sha256 IS NULL OR length(sha256) = 64', name=op.f('ck_evidence_sha256_length')),
        sa.CheckConstraint(
            ' + '.join(f'({column} IS NOT NULL)' for column, _ in SUBJECTS) + ' = 1',
            name=op.f('ck_evidence_exactly_one_subject'),
        ),
        sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_evidence_investigation_id_investigations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_evidence_source_id_sources'), ondelete='SET NULL'),
        *(
            sa.ForeignKeyConstraint([column], [f'{table}.id'], name=op.f(f'fk_evidence_{column}_{table}'), ondelete='CASCADE')
            for column, table in SUBJECTS
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_evidence')),
        *(sa.UniqueConstraint(column, name=op.f(f'uq_evidence_{column}')) for column, _ in SUBJECTS),
    )
    with op.batch_alter_table('evidence', schema=None) as batch_op:
        batch_op.create_index('ix_evidence_investigation_type', ['investigation_id', 'evidence_type'], unique=False)
        batch_op.create_index('ix_evidence_investigation_status', ['investigation_id', 'status'], unique=False)
        batch_op.create_index(batch_op.f('ix_evidence_source_id'), ['source_id'], unique=False)

    op.create_table(
        'correlations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('investigation_id', sa.Integer(), nullable=False),
        sa.Column('correlation_type', _enum('correlation_type', CORRELATION_TYPES), nullable=False),
        sa.Column('evidence_a_id', sa.Integer(), nullable=False),
        sa.Column('evidence_b_id', sa.Integer(), nullable=False),
        sa.Column('strength', sa.Float(), nullable=False),
        sa.Column('explanation', sa.Text(), nullable=False),
        sa.Column('details', sa.JSON(), nullable=True),
        sa.Column('status', _enum('correlation_status', REVIEW), server_default='UNREVIEWED', nullable=False),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint(_in('correlation_type', CORRELATION_TYPES), name=op.f('ck_correlations_correlation_type')),
        sa.CheckConstraint(_in('status', REVIEW), name=op.f('ck_correlations_correlation_status')),
        sa.CheckConstraint('strength BETWEEN 0 AND 1', name=op.f('ck_correlations_strength_range')),
        sa.CheckConstraint('evidence_a_id != evidence_b_id', name=op.f('ck_correlations_distinct_evidence')),
        sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_correlations_investigation_id_investigations'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['evidence_a_id'], ['evidence.id'], name=op.f('fk_correlations_evidence_a_id_evidence'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['evidence_b_id'], ['evidence.id'], name=op.f('fk_correlations_evidence_b_id_evidence'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_correlations')),
        sa.UniqueConstraint(
            'investigation_id', 'correlation_type', 'evidence_a_id', 'evidence_b_id',
            name=op.f('uq_correlations_investigation_id_correlation_type_evidence_a_id_evidence_b_id'),
        ),
    )
    with op.batch_alter_table('correlations', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_correlations_evidence_a_id'), ['evidence_a_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_correlations_evidence_b_id'), ['evidence_b_id'], unique=False)
        batch_op.create_index('ix_correlations_investigation_status', ['investigation_id', 'status'], unique=False)


def downgrade() -> None:
    """Downgrade schema: restore the Phase 2 tables (refuses if Phase 8 evidence/correlations exist)."""
    _require_empty()
    op.drop_table('correlations')
    op.drop_table('evidence')

    op.create_table('evidence',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=True),
    sa.Column('evidence_type', sa.Enum('PROFILE', 'IMAGE', 'TEXT', 'LINK', 'METADATA', 'SIMILARITY_RESULT', 'OTHER', name='evidence_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('content', sa.Text(), nullable=True),
    sa.Column('url', sa.String(length=1000), nullable=True),
    sa.Column('sha256', sa.String(length=64), nullable=True),
    sa.Column('collected_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("evidence_type IN ('PROFILE', 'IMAGE', 'TEXT', 'LINK', 'METADATA', 'SIMILARITY_RESULT', 'OTHER')", name=op.f('ck_evidence_evidence_type')),
    sa.CheckConstraint('sha256 IS NULL OR length(sha256) = 64', name=op.f('ck_evidence_sha256_length')),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_evidence_investigation_id_investigations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_evidence_source_id_sources'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_evidence'))
    )
    with op.batch_alter_table('evidence', schema=None) as batch_op:
        batch_op.create_index('ix_evidence_investigation_type', ['investigation_id', 'evidence_type'], unique=False)
        batch_op.create_index(batch_op.f('ix_evidence_source_id'), ['source_id'], unique=False)

    op.create_table('correlations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=False),
    sa.Column('entity_a_type', sa.Enum('INPUT', 'PROFILE', 'SOURCE', 'IMAGE', 'FACE', 'SIMILARITY_RESULT', 'EVIDENCE', name='entity_a_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('entity_a_id', sa.Integer(), nullable=False),
    sa.Column('entity_b_type', sa.Enum('INPUT', 'PROFILE', 'SOURCE', 'IMAGE', 'FACE', 'SIMILARITY_RESULT', 'EVIDENCE', name='entity_b_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('entity_b_id', sa.Integer(), nullable=False),
    sa.Column('relationship_type', sa.Enum('FOUND_ON', 'REFERENCES', 'CONTAINS', 'ASSOCIATED_WITH', 'SIMILAR_TO', 'SUPPORTED_BY', name='relationship_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('confidence', sa.Float(), nullable=False),
    sa.Column('explanation', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("entity_a_type IN ('INPUT', 'PROFILE', 'SOURCE', 'IMAGE', 'FACE', 'SIMILARITY_RESULT', 'EVIDENCE')", name=op.f('ck_correlations_entity_a_type')),
    sa.CheckConstraint("entity_b_type IN ('INPUT', 'PROFILE', 'SOURCE', 'IMAGE', 'FACE', 'SIMILARITY_RESULT', 'EVIDENCE')", name=op.f('ck_correlations_entity_b_type')),
    sa.CheckConstraint("relationship_type IN ('FOUND_ON', 'REFERENCES', 'CONTAINS', 'ASSOCIATED_WITH', 'SIMILAR_TO', 'SUPPORTED_BY')", name=op.f('ck_correlations_relationship_type')),
    sa.CheckConstraint('NOT (entity_a_type = entity_b_type AND entity_a_id = entity_b_id)', name=op.f('ck_correlations_distinct_entities')),
    sa.CheckConstraint('confidence BETWEEN 0 AND 1', name=op.f('ck_correlations_confidence_range')),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_correlations_investigation_id_investigations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_correlations'))
    )
    with op.batch_alter_table('correlations', schema=None) as batch_op:
        batch_op.create_index('ix_correlations_entity_a', ['investigation_id', 'entity_a_type', 'entity_a_id'], unique=False)
        batch_op.create_index('ix_correlations_entity_b', ['investigation_id', 'entity_b_type', 'entity_b_id'], unique=False)
