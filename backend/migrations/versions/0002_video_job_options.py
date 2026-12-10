"""Add Skill and model preferences to video jobs."""
from alembic import op
import sqlalchemy as sa

revision = "0002_video_job_options"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table("video_jobs") as batch:
        batch.add_column(sa.Column("skill_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("reasoning_level", sa.String(length=20), nullable=False, server_default="medium"))
        batch.add_column(sa.Column("model_preference", sa.String(length=120), nullable=False, server_default="auto"))
        batch.create_foreign_key("fk_video_jobs_skill_id_skills", "skills", ["skill_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_video_jobs_skill_id", ["skill_id"])

def downgrade():
    with op.batch_alter_table("video_jobs") as batch:
        batch.drop_index("ix_video_jobs_skill_id")
        batch.drop_constraint("fk_video_jobs_skill_id_skills", type_="foreignkey")
        batch.drop_column("model_preference")
        batch.drop_column("reasoning_level")
        batch.drop_column("skill_id")
