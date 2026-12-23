"""Give every organization an owner

Registration used to create the founding member as 'admin'. Roles are now
enforced and only an owner may manage billing, so an organization without an
owner would be locked out of it. Promote the earliest active admin of each
ownerless organization.

Revision ID: 20261223_founders_owner
Revises: 20261223_sub_cancel_flag
Create Date: 2026-12-23
"""
from alembic import op

revision = '20261223_founders_owner'
down_revision = '20261223_sub_cancel_flag'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        UPDATE org_members SET role = 'owner'
        WHERE id IN (
            SELECT DISTINCT ON (m.org_id) m.id
            FROM org_members m
            WHERE m.status = 'active'
              AND m.role = 'admin'
              AND NOT EXISTS (
                  SELECT 1 FROM org_members o
                  WHERE o.org_id = m.org_id AND o.role = 'owner' AND o.status = 'active'
              )
            ORDER BY m.org_id, m.created_at ASC, m.id ASC
        )
    """)


def downgrade():
    # Not reversible: which owners were promoted is not recorded
    pass
