"""Language: what an organization's findings and reports are written in, and each person's own

Revision ID: 20261226_language
Revises: 20261225_file_purged_at
"""
from alembic import op
import sqlalchemy as sa

revision = '20261226_language'
down_revision = '20261225_file_purged_at'
branch_labels = None
depends_on = None


def upgrade():
    # Existing organizations keep English: their findings were written in it
    op.add_column('organizations', sa.Column('language', sa.String(5), nullable=False, server_default='en'))
    op.add_column('users', sa.Column('language', sa.String(5), nullable=True))


def downgrade():
    op.drop_column('users', 'language')
    op.drop_column('organizations', 'language')
