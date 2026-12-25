"""Billing: when a payment first failed, and the provider's events already handled

Revision ID: 20261230_billing
Revises: 20261229_file_revisions
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '20261230_billing'
down_revision = '20261229_file_revisions'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('subscriptions', sa.Column('past_due_since', sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        'billing_events',
        sa.Column('id', sa.String(255), primary_key=True),          # the provider's own event id
        sa.Column('type', sa.String(100), nullable=False),
        sa.Column('org_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('organizations.id', ondelete='CASCADE'),
                  nullable=True, index=True),
        sa.Column('outcome', sa.String(255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table('billing_events')
    op.drop_column('subscriptions', 'past_due_since')
