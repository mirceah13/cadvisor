"""Add declared building details to submissions

Revision ID: 20261224_sub_declared
Revises: 20261223_founders_owner
Create Date: 2026-12-24
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261224_sub_declared'
down_revision = '20261223_founders_owner'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('submissions', sa.Column('declared', postgresql.JSONB(), nullable=True))


def downgrade():
    op.drop_column('submissions', 'declared')
