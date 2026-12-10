"""Add Skill and model preferences to video jobs."""
from alembic import op
import sqlalchemy as sa

revision = "0002_video_job_options"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def _columns():
    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        return {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(video_jobs)")}
    return {item["name"] for item in sa.inspect(connection).get_columns("video_jobs")}

def upgrade():
    # 0001 uses metadata.create_all on fresh databases, while older databases
    # already stamped at 0001 need these additions. Inspect the live table.
    columns = _columns()
    if "skill_id" not in columns:
        op.add_column("video_jobs", sa.Column("skill_id", sa.String(length=36), nullable=True))
    columns = _columns()
    if "reasoning_level" not in columns:
        op.add_column("video_jobs", sa.Column("reasoning_level", sa.String(length=20), nullable=False, server_default="medium"))
    columns = _columns()
    if "model_preference" not in columns:
        op.add_column("video_jobs", sa.Column("model_preference", sa.String(length=120), nullable=False, server_default="auto"))
    indexes = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("video_jobs")}
    if "ix_video_jobs_skill_id" not in indexes and "skill_id" in _columns():
        op.create_index("ix_video_jobs_skill_id", "video_jobs", ["skill_id"])

def downgrade():
    connection = op.get_bind()
    indexes = {item["name"] for item in sa.inspect(connection).get_indexes("video_jobs")}
    if "ix_video_jobs_skill_id" in indexes:
        op.drop_index("ix_video_jobs_skill_id", table_name="video_jobs")
    columns = _columns()
    if "model_preference" in columns:
        op.drop_column("video_jobs", "model_preference")
    columns = _columns()
    if "reasoning_level" in columns:
        op.drop_column("video_jobs", "reasoning_level")
    columns = _columns()
    if "skill_id" in columns:
        op.drop_column("video_jobs", "skill_id")
