"""Add structured pre-production plan and worker state to video jobs."""
from alembic import op
import sqlalchemy as sa

revision = "0006_video_production_pipeline"
down_revision = "0005_tool_job_progress"
branch_labels = None
depends_on = None


def _columns():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return {row[1] for row in bind.exec_driver_sql("PRAGMA table_info(video_jobs)")}
    return {item["name"] for item in sa.inspect(bind).get_columns("video_jobs")}


def upgrade():
    columns = _columns()
    additions = [
        ("stage", sa.String(48), False, "queued"),
        ("plan_json", sa.JSON(), True, None),
        ("error_message", sa.String(500), True, None),
        ("started_at", sa.DateTime(timezone=True), True, None),
        ("finished_at", sa.DateTime(timezone=True), True, None),
    ]
    for name, kind, nullable, default in additions:
        if name not in columns:
            kwargs = {"nullable": nullable}
            if default is not None:
                kwargs["server_default"] = default
            op.add_column("video_jobs", sa.Column(name, kind, **kwargs))


def downgrade():
    columns = _columns()
    for name in ("finished_at", "started_at", "error_message", "plan_json", "stage"):
        if name in columns:
            op.drop_column("video_jobs", name)
