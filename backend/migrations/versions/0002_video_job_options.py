"""Add Skill and model preferences to video jobs."""
from alembic import op
import sqlalchemy as sa

revision = "0002_video_job_options"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    # SQLite supports ADD COLUMN directly; avoid table recreation so existing
    # video job rows and their foreign keys remain untouched.
    op.add_column("video_jobs", sa.Column("skill_id", sa.String(length=36), nullable=True))
    op.add_column("video_jobs", sa.Column("reasoning_level", sa.String(length=20), nullable=False, server_default="medium"))
    op.add_column("video_jobs", sa.Column("model_preference", sa.String(length=120), nullable=False, server_default="auto"))
    op.create_index("ix_video_jobs_skill_id", "video_jobs", ["skill_id"])

def downgrade():
    op.drop_index("ix_video_jobs_skill_id", table_name="video_jobs")
    op.drop_column("video_jobs", "model_preference")
    op.drop_column("video_jobs", "reasoning_level")
    op.drop_column("video_jobs", "skill_id")
