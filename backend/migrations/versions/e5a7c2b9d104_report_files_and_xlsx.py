"""reports: XLSX type, generated-file size and SHA-256, safe error message

Revision ID: e5a7c2b9d104
Revises: c3d1f0a9e7b2
Create Date: 2026-10-03

Non-destructive: existing report rows are kept. Downgrade refuses if XLSX reports exist (the old
CHECK would reject them) and otherwise drops the new columns.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5a7c2b9d104'
down_revision: Union[str, Sequence[str], None] = 'c3d1f0a9e7b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('reports', schema=None) as batch_op:
        batch_op.add_column(sa.Column('file_size', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('sha256', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('error_message', sa.String(length=300), nullable=True))
        batch_op.drop_constraint(op.f('ck_reports_report_type'), type_='check')
        batch_op.create_check_constraint(op.f('ck_reports_report_type'), "report_type IN ('PDF', 'JSON', 'CSV', 'XLSX')")
        batch_op.create_check_constraint(op.f('ck_reports_sha256_length'), 'sha256 IS NULL OR length(sha256) = 64')
        batch_op.create_check_constraint(op.f('ck_reports_file_size_non_negative'), 'file_size IS NULL OR file_size >= 0')


def downgrade() -> None:
    """Downgrade schema."""
    count = op.get_bind().exec_driver_sql("SELECT count(*) FROM reports WHERE report_type = 'XLSX'").scalar()
    if count:
        raise RuntimeError(f'{count} XLSX report(s) exist; delete them before downgrading')
    with op.batch_alter_table('reports', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_reports_file_size_non_negative'), type_='check')
        batch_op.drop_constraint(op.f('ck_reports_sha256_length'), type_='check')
        batch_op.drop_constraint(op.f('ck_reports_report_type'), type_='check')
        batch_op.create_check_constraint(op.f('ck_reports_report_type'), "report_type IN ('PDF', 'JSON', 'CSV')")
        batch_op.drop_column('error_message')
        batch_op.drop_column('sha256')
        batch_op.drop_column('file_size')
