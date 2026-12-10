from datetime import datetime,timezone
from uuid import uuid4
from sqlalchemy import DateTime,ForeignKey,String,Text,UniqueConstraint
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
