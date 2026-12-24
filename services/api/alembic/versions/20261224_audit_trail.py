"""Audit trail: who acted, records that cannot be edited, hashed one-time tokens

Revision ID: 20261224_audit_trail
Revises: 20261224_sub_declared
Create Date: 2026-12-24
"""
from alembic import op
import sqlalchemy as sa

revision = '20261224_audit_trail'
down_revision = '20261224_sub_declared'
branch_labels = None
depends_on = None


def upgrade():
    # Who acted, as they were known then: a later rename or removal does not rewrite history
    op.add_column('audit_logs', sa.Column('actor_email', sa.String(320), nullable=True))
    op.create_index('ix_audit_org_created', 'audit_logs', ['org_id', sa.text('created_at DESC')])
    op.create_index('ix_audit_resource', 'audit_logs', ['resource_type', 'resource_id'])

    # An audit record is written once. Deleting an organization still removes its records with it.
    op.execute("""
        CREATE FUNCTION audit_logs_refuse_update() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit records cannot be changed';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER audit_logs_no_update BEFORE UPDATE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION audit_logs_refuse_update()
    """)

    # One-time tokens are stored hashed from now on: a copy of the database must not
    # yield a working password-reset or verification link. Links already sent keep working.
    for column in ('password_reset_token', 'email_verify_token'):
        op.execute(f"""
            UPDATE users SET {column} = encode(sha256(convert_to({column}, 'UTF8')), 'hex')
            WHERE {column} IS NOT NULL
        """)


def downgrade():
    # Hashed tokens cannot be turned back; outstanding links stop working
    op.execute("UPDATE users SET password_reset_token = NULL, email_verify_token = NULL")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_update ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_refuse_update()")
    op.drop_index('ix_audit_resource', table_name='audit_logs')
    op.drop_index('ix_audit_org_created', table_name='audit_logs')
    op.drop_column('audit_logs', 'actor_email')
