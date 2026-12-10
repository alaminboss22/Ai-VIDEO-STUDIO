"""Add Skill and model preferences to video jobs."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_video_job_options"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    # The initial compatibility migration uses current metadata.create_all(),
    # so fresh databases may already contain these columns. Existing databases
    # stamped at 0001 may not; add only missing columns.
    inspector = inspect(op.get_bind())
    columns = {item["name"] for item in inspector.get_columns("video_jobs")}
    if "skill_id" not in columns:
        op.add_column("video_jobs", sa.Column("skill_id", sa.String(length=36), nullable=True))
    if "reasoning_level" not in columns:
        op.add_column("video_jobs", sa.Column("reasoning_level", sa.String(length=20), nullable=False, server_default="medium"))
    if "model_preference" not in columns:
        op.add_column("video_jobs", sa.Column("model_preference", sa.String(length=120), nullable=False, server_default="auto"))
    indexes = {item["name"] for item in inspect(op.get_bind()).get_indexes("video_jobs")}
    if "ix_video_jobs_skill_id" not in indexes:
        op.create_index("ix_video_jobs_skill_id", "video_jobs", ["skill_id"])

def downgrade():
    indexes = {item["name"] for item in inspect(op.get_bind()).get_indexes("video_jobs")}
    if "ix_video_jobs_skill_id" in indexes:
        op.drop_index("ix_video_jobs_skill_id", table_name="video_jobs")
    columns = {item["name"] for item in inspect(op.get_bind()).get_columns("video_jobs")}
    if "model_preference" in columns:
        op.drop_column("video_jobs", "model_preference")
    if "reasoning_level" in columns:
        op.drop_column("video_jobs", "reasoning_level")
    if "skill_id" in columns:
        op.drop_column("video_jobs", "skill_id")
