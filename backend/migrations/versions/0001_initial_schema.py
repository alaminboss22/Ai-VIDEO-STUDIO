"""Initial schema, including compatibility with early workspace tables."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from app.database import Base
from app import models
revision="0001_initial"
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    inspector=inspect(op.get_bind())
    if "users" in inspector.get_table_names():
        columns={c["name"] for c in inspector.get_columns("users")}
        if "role" not in columns:
            op.add_column("users",sa.Column("role",sa.String(length=20),nullable=False,server_default="user"))
        if "is_active" not in columns:
            op.add_column("users",sa.Column("is_active",sa.Boolean(),nullable=False,server_default=sa.true()))
    Base.metadata.create_all(bind=op.get_bind())
def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
