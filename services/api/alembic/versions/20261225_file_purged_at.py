"""Files: when the stored copy of a deleted file was removed for good

Revision ID: 20261225_file_purged_at
Revises: 20261224_audit_trail
"""
from alembic import op
import sqlalchemy as sa

revision = '20261225_file_purged_at'
down_revision = '20261224_audit_trail'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('files', sa.Column('purged_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('files', 'purged_at')
