"""Regulation pack: a shared regulation has no organization and no uploader

Revision ID: 20261228_regulation_pack
Revises: 20261227_review
"""
from alembic import op

revision = '20261228_regulation_pack'
down_revision = '20261227_review'
branch_labels = None
depends_on = None


def upgrade():
    # knowledge_sources.org_id is already nullable; a shared source is loaded by a command, not a person
    op.alter_column('knowledge_sources', 'uploaded_by', nullable=True)


def downgrade():
    op.execute("DELETE FROM knowledge_sources WHERE org_id IS NULL")
    op.alter_column('knowledge_sources', 'uploaded_by', nullable=False)
