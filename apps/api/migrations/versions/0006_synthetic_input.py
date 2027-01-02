"""Permanent mark that one saved version of a claim's facts was stated to be made up.

The table starts empty. Claims saved earlier are left unmarked on purpose: nothing
recorded the statement for them, so it must not be invented by a migration.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0006_synthetic_input"
down_revision = "0005_agent_admission"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "synthetic_input",
        sa.Column("tenant_id", UUID, primary_key=True),
        sa.Column("request_id", sa.String(120), primary_key=True),
        sa.Column("revision", sa.Integer, primary_key=True, autoincrement=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "request_id", "revision"],
            [
                "case_input_revision.tenant_id",
                "case_input_revision.request_id",
                "case_input_revision.revision",
            ],
        ),
    )
    op.execute("""CREATE TRIGGER synthetic_input_immutable
BEFORE UPDATE OR DELETE ON synthetic_input
FOR EACH ROW EXECUTE FUNCTION review_audit_append_only()""")


def downgrade():
    raise RuntimeError("Synthetic marks are forward-only; restore the backup instead")
