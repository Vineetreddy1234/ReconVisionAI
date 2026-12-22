"""initial schema: users, investigations and all investigation data tables

Revision ID: 96261821cd18
Revises: 
Create Date: 2026-10-02 21:56:08.594887

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '96261821cd18'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('sources',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('source_type', sa.Enum('CODE_HOSTING', 'SOCIAL_MEDIA', 'FORUM', 'WEBSITE', 'OTHER', name='source_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('base_url', sa.String(length=500), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('1'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("source_type IN ('CODE_HOSTING', 'SOCIAL_MEDIA', 'FORUM', 'WEBSITE', 'OTHER')", name=op.f('ck_sources_source_type')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sources')),
    sa.UniqueConstraint('name', name=op.f('uq_sources_name'))
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('display_name', sa.String(length=120), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('1'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_table('investigations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('owner_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('status', sa.Enum('DRAFT', 'ACTIVE', 'COMPLETED', 'ARCHIVED', name='investigation_status', native_enum=False, create_constraint=False, length=32), server_default='DRAFT', nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("status IN ('DRAFT', 'ACTIVE', 'COMPLETED', 'ARCHIVED')", name=op.f('ck_investigations_investigation_status')),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_investigations_owner_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_investigations'))
    )
    with op.batch_alter_table('investigations', schema=None) as batch_op:
        batch_op.create_index('ix_investigations_owner_status', ['owner_id', 'status'], unique=False)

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

    op.create_table('images',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=True),
    sa.Column('file_name', sa.String(length=255), nullable=False),
    sa.Column('file_path', sa.String(length=1000), nullable=False),
    sa.Column('mime_type', sa.String(length=100), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('width', sa.Integer(), nullable=True),
    sa.Column('height', sa.Integer(), nullable=True),
    sa.Column('file_size', sa.Integer(), nullable=False),
    sa.Column('source_type', sa.Enum('UPLOADED', 'AUTHORIZED_DATASET', 'EXPORTED_EVIDENCE', name='image_source_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("investigation_id IS NOT NULL OR source_type = 'AUTHORIZED_DATASET'", name=op.f('ck_images_owned_unless_dataset')),
    sa.CheckConstraint("source_type IN ('UPLOADED', 'AUTHORIZED_DATASET', 'EXPORTED_EVIDENCE')", name=op.f('ck_images_image_source_type')),
    sa.CheckConstraint('file_size >= 0', name=op.f('ck_images_file_size_non_negative')),
    sa.CheckConstraint('height IS NULL OR height > 0', name=op.f('ck_images_height_positive')),
    sa.CheckConstraint('length(sha256) = 64', name=op.f('ck_images_sha256_length')),
    sa.CheckConstraint('width IS NULL OR width > 0', name=op.f('ck_images_width_positive')),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_images_investigation_id_investigations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_images')),
    sa.UniqueConstraint('investigation_id', 'sha256', name=op.f('uq_images_investigation_id_sha256'))
    )
    with op.batch_alter_table('images', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_images_investigation_id'), ['investigation_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_images_sha256'), ['sha256'], unique=False)

    op.create_table('profiles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=255), nullable=False),
    sa.Column('display_name', sa.String(length=255), nullable=True),
    sa.Column('profile_url', sa.String(length=1000), nullable=False),
    sa.Column('bio', sa.Text(), nullable=True),
    sa.Column('avatar_url', sa.String(length=1000), nullable=True),
    sa.Column('metadata', sa.JSON(), nullable=True),
    sa.Column('discovered_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_profiles_investigation_id_investigations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_profiles_source_id_sources'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_profiles')),
    sa.UniqueConstraint('investigation_id', 'source_id', 'username', name=op.f('uq_profiles_investigation_id_source_id_username'))
    )
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_profiles_investigation_id'), ['investigation_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_profiles_source_id'), ['source_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_profiles_username'), ['username'], unique=False)

    op.create_table('reports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=False),
    sa.Column('report_type', sa.Enum('PDF', 'JSON', 'CSV', name='report_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('file_path', sa.String(length=1000), nullable=True),
    sa.Column('status', sa.Enum('PENDING', 'GENERATING', 'COMPLETED', 'FAILED', name='report_status', native_enum=False, create_constraint=False, length=32), server_default='PENDING', nullable=False),
    sa.Column('generated_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("report_type IN ('PDF', 'JSON', 'CSV')", name=op.f('ck_reports_report_type')),
    sa.CheckConstraint("status != 'COMPLETED' OR (file_path IS NOT NULL AND generated_at IS NOT NULL)", name=op.f('ck_reports_completed_has_file')),
    sa.CheckConstraint("status IN ('PENDING', 'GENERATING', 'COMPLETED', 'FAILED')", name=op.f('ck_reports_report_status')),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_reports_investigation_id_investigations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reports'))
    )
    with op.batch_alter_table('reports', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_reports_investigation_id'), ['investigation_id'], unique=False)

    op.create_table('timeline_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=False),
    sa.Column('event_type', sa.Enum('INVESTIGATION_CREATED', 'SEARCH_STARTED', 'PROFILE_DISCOVERED', 'IMAGE_ADDED', 'FACE_DETECTED', 'SIMILARITY_COMPLETED', 'EVIDENCE_ADDED', 'REPORT_GENERATED', name='timeline_event_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('event_time', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("event_type IN ('INVESTIGATION_CREATED', 'SEARCH_STARTED', 'PROFILE_DISCOVERED', 'IMAGE_ADDED', 'FACE_DETECTED', 'SIMILARITY_COMPLETED', 'EVIDENCE_ADDED', 'REPORT_GENERATED')", name=op.f('ck_timeline_events_timeline_event_type')),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_timeline_events_investigation_id_investigations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_timeline_events'))
    )
    with op.batch_alter_table('timeline_events', schema=None) as batch_op:
        batch_op.create_index('ix_timeline_events_investigation_time', ['investigation_id', 'event_time'], unique=False)

    op.create_table('faces',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('image_id', sa.Integer(), nullable=False),
    sa.Column('face_index', sa.Integer(), nullable=False),
    sa.Column('x', sa.Integer(), nullable=False),
    sa.Column('y', sa.Integer(), nullable=False),
    sa.Column('width', sa.Integer(), nullable=False),
    sa.Column('height', sa.Integer(), nullable=False),
    sa.Column('quality_score', sa.Float(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint('face_index >= 0', name=op.f('ck_faces_face_index_non_negative')),
    sa.CheckConstraint('quality_score IS NULL OR (quality_score BETWEEN 0 AND 1)', name=op.f('ck_faces_quality_score_range')),
    sa.CheckConstraint('width > 0 AND height > 0', name=op.f('ck_faces_size_positive')),
    sa.CheckConstraint('x >= 0 AND y >= 0', name=op.f('ck_faces_origin_non_negative')),
    sa.ForeignKeyConstraint(['image_id'], ['images.id'], name=op.f('fk_faces_image_id_images'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_faces')),
    sa.UniqueConstraint('image_id', 'face_index', name=op.f('uq_faces_image_id_face_index'))
    )
    with op.batch_alter_table('faces', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_faces_image_id'), ['image_id'], unique=False)

    op.create_table('investigation_inputs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=False),
    sa.Column('input_type', sa.Enum('USERNAME', 'IMAGE', name='input_type', native_enum=False, create_constraint=False, length=32), nullable=False),
    sa.Column('input_value', sa.String(length=500), nullable=False),
    sa.Column('image_id', sa.Integer(), nullable=True),
    sa.Column('metadata', sa.JSON(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint("input_type != 'IMAGE' OR image_id IS NOT NULL", name=op.f('ck_investigation_inputs_image_input_has_image')),
    sa.CheckConstraint("input_type IN ('USERNAME', 'IMAGE')", name=op.f('ck_investigation_inputs_input_type')),
    sa.ForeignKeyConstraint(['image_id'], ['images.id'], name=op.f('fk_investigation_inputs_image_id_images'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_investigation_inputs_investigation_id_investigations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_investigation_inputs'))
    )
    with op.batch_alter_table('investigation_inputs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_investigation_inputs_investigation_id'), ['investigation_id'], unique=False)

    op.create_table('embeddings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('face_id', sa.Integer(), nullable=False),
    sa.Column('model_name', sa.String(length=100), nullable=False),
    sa.Column('model_version', sa.String(length=50), nullable=False),
    sa.Column('dimension', sa.Integer(), nullable=False),
    sa.Column('vector_path', sa.String(length=1000), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint('dimension > 0', name=op.f('ck_embeddings_dimension_positive')),
    sa.ForeignKeyConstraint(['face_id'], ['faces.id'], name=op.f('fk_embeddings_face_id_faces'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_embeddings')),
    sa.UniqueConstraint('face_id', 'model_name', 'model_version', name=op.f('uq_embeddings_face_id_model_name_model_version')),
    sa.UniqueConstraint('vector_path', name=op.f('uq_embeddings_vector_path'))
    )
    with op.batch_alter_table('embeddings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_embeddings_face_id'), ['face_id'], unique=False)

    op.create_table('similarity_results',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('investigation_id', sa.Integer(), nullable=False),
    sa.Column('reference_face_id', sa.Integer(), nullable=False),
    sa.Column('candidate_face_id', sa.Integer(), nullable=False),
    sa.Column('similarity_score', sa.Float(), nullable=False),
    sa.Column('distance', sa.Float(), nullable=True),
    sa.Column('model_name', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.CheckConstraint('distance IS NULL OR distance >= 0', name=op.f('ck_similarity_results_distance_non_negative')),
    sa.CheckConstraint('reference_face_id != candidate_face_id', name=op.f('ck_similarity_results_distinct_faces')),
    sa.CheckConstraint('similarity_score BETWEEN -1 AND 1', name=op.f('ck_similarity_results_similarity_score_range')),
    sa.ForeignKeyConstraint(['candidate_face_id'], ['faces.id'], name=op.f('fk_similarity_results_candidate_face_id_faces'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_similarity_results_investigation_id_investigations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['reference_face_id'], ['faces.id'], name=op.f('fk_similarity_results_reference_face_id_faces'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_similarity_results'))
    )
    with op.batch_alter_table('similarity_results', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_similarity_results_candidate_face_id'), ['candidate_face_id'], unique=False)
        batch_op.create_index('ix_similarity_results_investigation_score', ['investigation_id', 'similarity_score'], unique=False)
        batch_op.create_index(batch_op.f('ix_similarity_results_reference_face_id'), ['reference_face_id'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('similarity_results', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_similarity_results_reference_face_id'))
        batch_op.drop_index('ix_similarity_results_investigation_score')
        batch_op.drop_index(batch_op.f('ix_similarity_results_candidate_face_id'))

    op.drop_table('similarity_results')
    with op.batch_alter_table('embeddings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_embeddings_face_id'))

    op.drop_table('embeddings')
    with op.batch_alter_table('investigation_inputs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_investigation_inputs_investigation_id'))

    op.drop_table('investigation_inputs')
    with op.batch_alter_table('faces', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_faces_image_id'))

    op.drop_table('faces')
    with op.batch_alter_table('timeline_events', schema=None) as batch_op:
        batch_op.drop_index('ix_timeline_events_investigation_time')

    op.drop_table('timeline_events')
    with op.batch_alter_table('reports', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_reports_investigation_id'))

    op.drop_table('reports')
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_profiles_username'))
        batch_op.drop_index(batch_op.f('ix_profiles_source_id'))
        batch_op.drop_index(batch_op.f('ix_profiles_investigation_id'))

    op.drop_table('profiles')
    with op.batch_alter_table('images', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_images_sha256'))
        batch_op.drop_index(batch_op.f('ix_images_investigation_id'))

    op.drop_table('images')
    with op.batch_alter_table('evidence', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_evidence_source_id'))
        batch_op.drop_index('ix_evidence_investigation_type')

    op.drop_table('evidence')
    with op.batch_alter_table('correlations', schema=None) as batch_op:
        batch_op.drop_index('ix_correlations_entity_b')
        batch_op.drop_index('ix_correlations_entity_a')

    op.drop_table('correlations')
    with op.batch_alter_table('investigations', schema=None) as batch_op:
        batch_op.drop_index('ix_investigations_owner_status')

    op.drop_table('investigations')
    op.drop_table('users')
    op.drop_table('sources')
