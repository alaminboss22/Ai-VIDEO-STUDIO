from typing import Annotated
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from app.dependencies import DbSession,get_current_user,require_csrf
from app.models import Conversation,Message,Project,User,UserSession,now_utc
from app.schemas import ConversationCreate,ConversationOutput,MessageCreate,MessageOutput,ProjectCreate,ProjectOutput
router=APIRouter(prefix="/api",tags=["workspace"])
CurrentUser=Annotated[User,Depends(get_current_user)]
CsrfSession=Annotated[UserSession,Depends(require_csrf)]
@router.get("/projects",response_model=list[ProjectOutput])
def list_projects(db:DbSession,user:CurrentUser):
    return db.scalars(select(Project).where(Project.owner_id==user.id).order_by(Project.updated_at.desc())).all()
@router.post("/projects",response_model=ProjectOutput,status_code=201)
def create_project(payload:ProjectCreate,db:DbSession,user:CurrentUser,_csrf:CsrfSession):
    name=payload.name.strip()
    if not name: raise HTTPException(422,detail="Project name cannot be empty")
    item=Project(owner_id=user.id,name=name,description=payload.description)
    db.add(item); db.commit(); db.refresh(item); return item
@router.get("/conversations",response_model=list[ConversationOutput])
def list_conversations(db:DbSession,user:CurrentUser):
    return db.scalars(select(Conversation).where(Conversation.owner_id==user.id).order_by(Conversation.updated_at.desc())).all()
@router.post("/conversations",response_model=ConversationOutput,status_code=201)
def create_conversation(payload:ConversationCreate,db:DbSession,user:CurrentUser,_csrf:CsrfSession):
    if payload.project_id and not db.scalar(select(Project).where(Project.id==payload.project_id,Project.owner_id==user.id)):
        raise HTTPException(404,detail="Project not found")
    title=payload.title.strip()
    if not title: raise HTTPException(422,detail="Conversation title cannot be empty")
    item=Conversation(owner_id=user.id,project_id=payload.project_id,title=title)
    db.add(item); db.commit(); db.refresh(item); return item
@router.get("/conversations/{conversation_id}/messages",response_model=list[MessageOutput])
def list_messages(conversation_id:str,db:DbSession,user:CurrentUser):
    convo=db.scalar(select(Conversation).where(Conversation.id==conversation_id,Conversation.owner_id==user.id))
    if not convo: raise HTTPException(404,detail="Conversation not found")
    return db.scalars(select(Message).where(Message.conversation_id==convo.id).order_by(Message.created_at)).all()
@router.post("/conversations/{conversation_id}/messages",response_model=MessageOutput,status_code=201)
def add_message(conversation_id:str,payload:MessageCreate,db:DbSession,user:CurrentUser,_csrf:CsrfSession):
    convo=db.scalar(select(Conversation).where(Conversation.id==conversation_id,Conversation.owner_id==user.id))
    if not convo: raise HTTPException(404,detail="Conversation not found")
    msg=Message(conversation_id=convo.id,role=payload.role,content=payload.content)
    db.add(msg); convo.updated_at=now_utc(); db.commit(); db.refresh(msg); return msg
