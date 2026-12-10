"""Add progress and stage to tool execution jobs."""
from alembic import op
import sqlalchemy as sa
revision = "0005_tool_job_progress"
down_revision = "0004_tool_execution_jobs"
branch_labels = None
depends_on = None

def upgrade():
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("tool_execution_jobs")}
    if "progress" not in columns:
        op.add_column("tool_execution_jobs", sa.Column("progress", sa.Integer(), nullable=False, server_default="0"))
    if "stage" not in columns:
        op.add_column("tool_execution_jobs", sa.Column("stage", sa.String(40), nullable=False, server_default="queued"))

def downgrade():
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("tool_execution_jobs")}
    if "stage" in columns: op.drop_column("tool_execution_jobs", "stage")
    if "progress" in columns: op.drop_column("tool_execution_jobs", "progress")
