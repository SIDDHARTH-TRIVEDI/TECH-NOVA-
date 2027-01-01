"""More detail for every audit entry, and protection against changing or deleting entries.

The new columns stay empty for older entries, whose hashes remain valid. The same change for Cloudflare D1 is in
migrations/d1/0002_audit_details.sql.
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = depends_on = None

COLUMNS = {
    "module": sa.String(20), "entity_type": sa.String(40), "entity_id": sa.String(64),
    "changes": sa.JSON(), "request_id": sa.String(36), "tx_hash": sa.String(66),
}


def upgrade() -> None:
    for name, kind in COLUMNS.items():
        op.add_column("audit_logs", sa.Column(name, kind, nullable=True))
    op.create_index("ix_audit_logs_entity_id", "audit_logs", ["entity_id"])
    if op.get_bind().dialect.name == "sqlite":
        for action, word in (("UPDATE", "changed"), ("DELETE", "deleted")):
            op.execute(f"CREATE TRIGGER audit_logs_no_{action.lower()} BEFORE {action} ON audit_logs "
                       f"BEGIN SELECT RAISE(ABORT, 'Entries of the audit log cannot be {word}'); END")
    else:
        op.execute("CREATE FUNCTION audit_logs_protect() RETURNS trigger LANGUAGE plpgsql AS "
                   "$$ BEGIN RAISE EXCEPTION 'Entries of the audit log cannot be changed or deleted'; END $$")
        op.execute("CREATE TRIGGER audit_logs_protect BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_logs FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_protect()")


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.execute("DROP TRIGGER audit_logs_no_update")
        op.execute("DROP TRIGGER audit_logs_no_delete")
    else:
        op.execute("DROP TRIGGER audit_logs_protect ON audit_logs")
        op.execute("DROP FUNCTION audit_logs_protect()")
    op.drop_index("ix_audit_logs_entity_id", "audit_logs")
    for name in reversed(COLUMNS):
        op.drop_column("audit_logs", name)
