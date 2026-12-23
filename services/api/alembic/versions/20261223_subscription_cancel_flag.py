"""Add cancel_at_period_end to subscriptions

Revision ID: 20261223_sub_cancel_flag
Revises: 20260329_auth_security
Create Date: 2026-12-23
"""
from alembic import op
import sqlalchemy as sa

revision = '20261223_sub_cancel_flag'
down_revision = '20260329_auth_security'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'subscriptions',
        sa.Column('cancel_at_period_end', sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column('subscriptions', 'cancel_at_period_end')
