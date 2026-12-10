from datetime import datetime,timezone
from uuid import uuid4
from sqlalchemy import Boolean,DateTime,ForeignKey,Integer,String,Text,UniqueConstraint,JSON
from sqlalchemy.orm import Mapped,mapped_column
from app.database import Base
def now_utc(): return datetime.now(timezone.utc)
def new_id(): return str(uuid4())
class User(Base):
    __tablename__="users"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    email:Mapped[str]=mapped_column(String(320),unique=True,index=True)
    password_hash:Mapped[str]=mapped_column(String(255))
    display_name:Mapped[str]=mapped_column(String(80))
    role:Mapped[str]=mapped_column(String(20),default="user",index=True)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
class UserSession(Base):
    __tablename__="user_sessions"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    token_hash:Mapped[str]=mapped_column(String(64),unique=True,index=True)
    csrf_token:Mapped[str]=mapped_column(String(64))
    expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
class Project(Base):
    __tablename__="projects"
    __table_args__=(UniqueConstraint("owner_id","name",name="uq_project_owner_name"),)
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    name:Mapped[str]=mapped_column(String(120))
    description:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc,onupdate=now_utc)
class Conversation(Base):
    __tablename__="conversations"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    project_id:Mapped[str|None]=mapped_column(ForeignKey("projects.id",ondelete="CASCADE"),nullable=True,index=True)
    title:Mapped[str]=mapped_column(String(160),default="New conversation")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc,onupdate=now_utc)
class Message(Base):
    __tablename__="messages"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    conversation_id:Mapped[str]=mapped_column(ForeignKey("conversations.id",ondelete="CASCADE"),index=True)
    role:Mapped[str]=mapped_column(String(20))
    content:Mapped[str]=mapped_column(Text)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
class ApiProvider(Base):
    __tablename__="api_providers"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    provider:Mapped[str]=mapped_column(String(40),unique=True,index=True)
    display_name:Mapped[str]=mapped_column(String(80))
    api_key_encrypted:Mapped[str|None]=mapped_column(Text,nullable=True)
    api_key_masked:Mapped[str|None]=mapped_column(String(40),nullable=True)
    base_url:Mapped[str|None]=mapped_column(String(500),nullable=True)
    enabled:Mapped[bool]=mapped_column(Boolean,default=False)
    settings_json:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc,onupdate=now_utc)
class VideoJob(Base):
    __tablename__="video_jobs"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    project_id:Mapped[str|None]=mapped_column(ForeignKey("projects.id",ondelete="SET NULL"),nullable=True,index=True)
    status:Mapped[str]=mapped_column(String(32),default="queued",index=True)
    stage:Mapped[str]=mapped_column(String(48),default="queued")
    progress:Mapped[int]=mapped_column(Integer,default=0)
    prompt:Mapped[str]=mapped_column(Text,default="")
    plan_json:Mapped[dict|None]=mapped_column(JSON,nullable=True)
    error_message:Mapped[str|None]=mapped_column(String(500),nullable=True)
    started_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    finished_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    skill_id:Mapped[str|None]=mapped_column(String(36),nullable=True,index=True)
    reasoning_level:Mapped[str]=mapped_column(String(20),default="medium")
    model_preference:Mapped[str]=mapped_column(String(120),default="auto")
    output_url:Mapped[str|None]=mapped_column(String(1000),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc,onupdate=now_utc)
class AuditLog(Base):
    __tablename__="audit_logs"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    actor_user_id:Mapped[str|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"),nullable=True,index=True)
    action:Mapped[str]=mapped_column(String(100),index=True)
    target_type:Mapped[str]=mapped_column(String(60))
    target_id:Mapped[str]=mapped_column(String(100))
    details_json:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)

class AiModel(Base):
    __tablename__="ai_models"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    provider_id:Mapped[str]=mapped_column(ForeignKey("api_providers.id",ondelete="CASCADE"),index=True)
    model_key:Mapped[str]=mapped_column(String(120))
    display_name:Mapped[str]=mapped_column(String(120))
    capability:Mapped[str]=mapped_column(String(40),default="text")
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)
    settings_json:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
class Skill(Base):
    __tablename__="skills"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    owner_id:Mapped[str|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"),nullable=True,index=True)
    slug:Mapped[str]=mapped_column(String(120),unique=True,index=True)
    name:Mapped[str]=mapped_column(String(160))
    description:Mapped[str]=mapped_column(Text,default="")
    version:Mapped[str]=mapped_column(String(40),default="1.0.0")
    content:Mapped[str]=mapped_column(Text,default="")
    source:Mapped[str]=mapped_column(String(30),default="upload")
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc,onupdate=now_utc)
class GithubRepository(Base):
    __tablename__="github_repositories"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    owner_id:Mapped[str|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"),nullable=True,index=True)
    full_name:Mapped[str]=mapped_column(String(200),unique=True,index=True)
    default_branch:Mapped[str]=mapped_column(String(100),default="main")
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    scan_status:Mapped[str]=mapped_column(String(30),default="not_scanned")
    last_scanned_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
class GithubTool(Base):
    __tablename__="github_tools"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    repository_id:Mapped[str]=mapped_column(ForeignKey("github_repositories.id",ondelete="CASCADE"),index=True)
    tool_name:Mapped[str]=mapped_column(String(160))
    manifest_json:Mapped[dict]=mapped_column(JSON,default=dict)
    file_path:Mapped[str]=mapped_column(String(500),default="")
    blob_sha:Mapped[str]=mapped_column(String(64),default="")
    language:Mapped[str]=mapped_column(String(40),default="unknown")
    review_status:Mapped[str]=mapped_column(String(30),default="pending_review",index=True)
    enabled:Mapped[bool]=mapped_column(Boolean,default=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
class MediaAsset(Base):
    __tablename__="media_assets"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    project_id:Mapped[str|None]=mapped_column(ForeignKey("projects.id",ondelete="SET NULL"),nullable=True,index=True)
    filename:Mapped[str]=mapped_column(String(255))
    mime_type:Mapped[str]=mapped_column(String(120))
    storage_key:Mapped[str]=mapped_column(String(500))
    size_bytes:Mapped[int]=mapped_column(Integer,default=0)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
class UsageLog(Base):
    __tablename__="usage_logs"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    user_id:Mapped[str|None]=mapped_column(ForeignKey("users.id",ondelete="SET NULL"),nullable=True,index=True)
    provider:Mapped[str]=mapped_column(String(60))
    model_key:Mapped[str]=mapped_column(String(120),default="")
    input_units:Mapped[int]=mapped_column(Integer,default=0)
    output_units:Mapped[int]=mapped_column(Integer,default=0)
    estimated_cost:Mapped[str]=mapped_column(String(40),default="0")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
class SystemSetting(Base):
    __tablename__="system_settings"
    key:Mapped[str]=mapped_column(String(120),primary_key=True)
    value_json:Mapped[dict]=mapped_column(JSON,default=dict)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc,onupdate=now_utc)


class ToolExecutionJob(Base):
    __tablename__="tool_execution_jobs"
    id:Mapped[str]=mapped_column(String(36),primary_key=True,default=new_id)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    tool_id:Mapped[str]=mapped_column(ForeignKey("github_tools.id",ondelete="CASCADE"),index=True)
    status:Mapped[str]=mapped_column(String(20),default="queued",index=True)
    progress:Mapped[int]=mapped_column(Integer,default=0)
    stage:Mapped[str]=mapped_column(String(40),default="queued")
    input_json:Mapped[dict]=mapped_column(JSON,default=dict)
    result_json:Mapped[dict|None]=mapped_column(JSON,nullable=True)
    error_message:Mapped[str|None]=mapped_column(String(500),nullable=True)
    attempt_count:Mapped[int]=mapped_column(Integer,default=0)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
    started_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    finished_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
