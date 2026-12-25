"""Review workflow: a submission's reviewer, and comments on findings

Revision ID: 20261227_review
Revises: 20261226_language
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261227_review'
down_revision = '20261226_language'
branch_labels = None
depends_on = None


def upgrade():
    # Who is asked to review the findings of this submission
    op.add_column('submissions', sa.Column('reviewer_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key('fk_submissions_reviewer', 'submissions', 'users', ['reviewer_id'], ['id'],
                          ondelete='SET NULL')
    op.create_index('ix_submissions_reviewer_id', 'submissions', ['reviewer_id'])
    # A note on a finding that does not change its status
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE feedbackaction ADD VALUE IF NOT EXISTS 'comment'")


def downgrade():
    # The enum value stays: Postgres cannot drop one, and nothing reads it once the code is gone
    op.drop_index('ix_submissions_reviewer_id', table_name='submissions')
    op.drop_constraint('fk_submissions_reviewer', 'submissions', type_='foreignkey')
    op.drop_column('submissions', 'reviewer_id')
