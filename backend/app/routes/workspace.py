from pathlib import Path
from uuid import uuid4
from typing import Annotated
from fastapi import APIRouter,Depends,HTTPException,UploadFile,File
from sqlalchemy import select
from app.dependencies import DbSession,get_current_user,require_csrf
from app.models import Conversation,Message,Project,User,UserSession,MediaAsset,VideoJob,Skill,now_utc
from app.settings import settings
from fastapi.responses import FileResponse
from app.schemas import ConversationCreate,ConversationOutput,MessageCreate,MessageOutput,ProjectCreate,ProjectOutput,VideoJobCreate,VideoJobOutput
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

ALLOWED_EXTENSIONS={".png",".jpg",".jpeg",".webp",".gif",".mp3",".wav",".m4a",".ogg",".mp4",".webm",".mov",".pdf",".txt",".md",".zip"}
@router.post("/files/upload",status_code=201)
async def upload_file(db:DbSession,user:CurrentUser,_csrf:CsrfSession,file:UploadFile=File(...)):
    filename=Path(file.filename or "upload").name
    suffix=Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(415,detail="File type is not supported")
    limit=settings.max_upload_mb*1024*1024
    content=await file.read(limit+1)
    if not content: raise HTTPException(400,detail="File is empty")
    if len(content)>limit: raise HTTPException(413,detail="File exceeds upload size limit")
    root=Path(settings.upload_dir)
    root.mkdir(parents=True,exist_ok=True)
    storage_name=f"{uuid4().hex}{suffix}"
    target=root/storage_name
    target.write_bytes(content)
    asset=MediaAsset(owner_id=user.id,filename=filename,mime_type=file.content_type or "application/octet-stream",
        storage_key=storage_name,size_bytes=len(content))
    db.add(asset);db.commit();db.refresh(asset)
    return {"id":asset.id,"filename":asset.filename,"mime_type":asset.mime_type,"size_bytes":asset.size_bytes}

@router.get("/files")
def list_files(db:DbSession,user:CurrentUser):
    rows=db.scalars(select(MediaAsset).where(MediaAsset.owner_id==user.id).order_by(MediaAsset.created_at.desc())).all()
    return [{"id":f.id,"filename":f.filename,"mime_type":f.mime_type,"size_bytes":f.size_bytes,"created_at":f.created_at} for f in rows]

@router.get("/files/{asset_id}")
def download_file(asset_id:str,db:DbSession,user:CurrentUser):
    asset=db.scalar(select(MediaAsset).where(MediaAsset.id==asset_id,MediaAsset.owner_id==user.id))
    if not asset: raise HTTPException(404,detail="File not found")
    target=Path(settings.upload_dir)/asset.storage_key
    if not target.is_file(): raise HTTPException(404,detail="Stored file is missing")
    return FileResponse(target,media_type=asset.mime_type,filename=asset.filename)

@router.get("/skills")
def list_available_skills(db:DbSession,user:CurrentUser):
    rows=db.scalars(select(Skill).where(Skill.is_active.is_(True)).order_by(Skill.name.asc())).all()
    return [{"id":item.id,"slug":item.slug,"name":item.name,"description":item.description,
             "version":item.version} for item in rows]

@router.post("/video-jobs",response_model=VideoJobOutput,status_code=202)
def create_video_job(payload:VideoJobCreate,db:DbSession,user:CurrentUser,_csrf:CsrfSession):
    if payload.project_id and not db.scalar(select(Project).where(Project.id==payload.project_id,Project.owner_id==user.id)):
        raise HTTPException(404,detail="Project not found")
    if payload.skill_id and not db.scalar(select(Skill).where(Skill.id==payload.skill_id,Skill.is_active.is_(True))):
        raise HTTPException(404,detail="Selected Skill is unavailable")
    job=VideoJob(owner_id=user.id,project_id=payload.project_id,prompt=payload.prompt.strip(),
                 skill_id=payload.skill_id,reasoning_level=payload.reasoning_level,
                 model_preference=payload.model_preference,status="awaiting_engine",progress=0)
    db.add(job);db.commit();db.refresh(job)
    return job

@router.get("/video-jobs",response_model=list[VideoJobOutput])
def list_video_jobs(db:DbSession,user:CurrentUser):
    return db.scalars(select(VideoJob).where(VideoJob.owner_id==user.id)
                      .order_by(VideoJob.created_at.desc()).limit(100)).all()
