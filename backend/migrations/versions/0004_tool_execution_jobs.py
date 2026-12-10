"""Create persistent queue for reviewed GitHub tool executions."""
from alembic import op
import sqlalchemy as sa
revision = "0004_tool_execution_jobs"
down_revision = "0003_github_tool_review"
branch_labels = None
depends_on = None

def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "tool_execution_jobs" not in inspector.get_table_names():
        op.create_table(
            "tool_execution_jobs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("tool_id", sa.String(36), sa.ForeignKey("github_tools.id", ondelete="CASCADE"), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
            sa.Column("input_json", sa.JSON(), nullable=False),
            sa.Column("result_json", sa.JSON(), nullable=True),
            sa.Column("error_message", sa.String(500), nullable=True),
            sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        )
    indexes = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("tool_execution_jobs")}
    for name, columns in [("ix_tool_execution_jobs_owner_id", ["owner_id"]),
                          ("ix_tool_execution_jobs_tool_id", ["tool_id"]),
                          ("ix_tool_execution_jobs_status", ["status"])]:
        if name not in indexes:
            op.create_index(name, "tool_execution_jobs", columns)

def downgrade():
    inspector = sa.inspect(op.get_bind())
    if "tool_execution_jobs" in inspector.get_table_names():
        for name in ("ix_tool_execution_jobs_status", "ix_tool_execution_jobs_tool_id", "ix_tool_execution_jobs_owner_id"):
            if name in {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("tool_execution_jobs")}:
                op.drop_index(name, table_name="tool_execution_jobs")
        op.drop_table("tool_execution_jobs")
