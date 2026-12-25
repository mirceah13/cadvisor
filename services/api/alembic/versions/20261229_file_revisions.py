"""File revisions: a file can replace an earlier file of the same submission

Revision ID: 20261229_file_revisions
Revises: 20261228_regulation_pack
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '20261229_file_revisions'
down_revision = '20261228_regulation_pack'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('files', sa.Column('replaces_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key('fk_files_replaces_id', 'files', 'files', ['replaces_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_files_replaces_id', 'files', ['replaces_id'])


def downgrade():
    op.drop_index('ix_files_replaces_id', table_name='files')
    op.drop_constraint('fk_files_replaces_id', 'files', type_='foreignkey')
    op.drop_column('files', 'replaces_id')
