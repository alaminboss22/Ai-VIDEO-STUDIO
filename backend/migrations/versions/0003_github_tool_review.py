"""Add GitHub scan metadata and human review state."""
from alembic import op
import sqlalchemy as sa
revision = "0003_github_tool_review"
down_revision = "0002_video_job_options"
branch_labels = None
depends_on = None
def _columns(table):
    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        return {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(" + table + ")")}
    return {item["name"] for item in sa.inspect(connection).get_columns(table)}
def upgrade():
    if "scan_status" not in _columns("github_repositories"):
        op.add_column("github_repositories", sa.Column("scan_status", sa.String(30), nullable=False, server_default="not_scanned"))
    if "last_scanned_at" not in _columns("github_repositories"):
        op.add_column("github_repositories", sa.Column("last_scanned_at", sa.DateTime(timezone=True), nullable=True))
    for name, kind, default in [
        ("file_path", sa.String(500), ""), ("blob_sha", sa.String(64), ""),
        ("language", sa.String(40), "unknown"), ("review_status", sa.String(30), "pending_review")
    ]:
        if name not in _columns("github_tools"):
            op.add_column("github_tools", sa.Column(name, kind, nullable=False, server_default=default))
    indexes = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("github_tools")}
    if "ix_github_tools_review_status" not in indexes:
        op.create_index("ix_github_tools_review_status", "github_tools", ["review_status"])
def downgrade():
    indexes = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("github_tools")}
    if "ix_github_tools_review_status" in indexes:
        op.drop_index("ix_github_tools_review_status", table_name="github_tools")
    for name in ("review_status", "language", "blob_sha", "file_path"):
        if name in _columns("github_tools"):
            op.drop_column("github_tools", name)
    if "last_scanned_at" in _columns("github_repositories"):
        op.drop_column("github_repositories", "last_scanned_at")
    if "scan_status" in _columns("github_repositories"):
        op.drop_column("scan_status")
