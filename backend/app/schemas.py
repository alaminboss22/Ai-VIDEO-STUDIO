from datetime import datetime
from pydantic import BaseModel,ConfigDict,EmailStr,Field
class RegisterInput(BaseModel):
    email:EmailStr
    password:str=Field(min_length=12,max_length=128)
    display_name:str=Field(min_length=1,max_length=80)
class LoginInput(BaseModel):
    email:EmailStr
    password:str=Field(min_length=1,max_length=128)
class UserOutput(BaseModel):
    id:str
    email:str
    display_name:str
    role:str
    is_active:bool
    created_at:datetime
    model_config=ConfigDict(from_attributes=True)
class AuthOutput(BaseModel):
    user:UserOutput
    csrf_token:str
class ProjectCreate(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    description:str=Field(default="",max_length=4000)
class ProjectOutput(BaseModel):
    id:str
    name:str
    description:str
    created_at:datetime
    updated_at:datetime
    model_config=ConfigDict(from_attributes=True)
class ConversationCreate(BaseModel):
    title:str=Field(default="New conversation",min_length=1,max_length=160)
    project_id:str|None=None
class ConversationOutput(BaseModel):
    id:str
    project_id:str|None
    title:str
    created_at:datetime
    updated_at:datetime
    model_config=ConfigDict(from_attributes=True)
class MessageCreate(BaseModel):
    role:str=Field(pattern="^(user|assistant|system)$")
    content:str=Field(min_length=1,max_length=30000)
class MessageOutput(BaseModel):
    id:str
    role:str
    content:str
    created_at:datetime
    model_config=ConfigDict(from_attributes=True)

class VideoJobCreate(BaseModel):
    prompt:str=Field(min_length=5,max_length=12000)
    project_id:str|None=None
    skill_id:str|None=None
    reasoning_level:str=Field(default="medium",pattern="^(low|medium|high)$")
    model_preference:str=Field(default="auto",max_length=120)
class VideoJobOutput(BaseModel):
    id:str
    project_id:str|None
    status:str
    stage:str
    progress:int
    prompt:str
    skill_id:str|None
    reasoning_level:str
    model_preference:str
    plan_json:dict|None
    error_message:str|None
    output_url:str|None
    started_at:datetime|None
    finished_at:datetime|None
    created_at:datetime
    updated_at:datetime
    model_config=ConfigDict(from_attributes=True)

class AgentRespondInput(BaseModel):
    conversation_id:str
    prompt:str=Field(min_length=1,max_length=12000)
    skill_id:str|None=None
    model_preference:str=Field(default="auto",max_length=120)
    reasoning_level:str=Field(default="medium",pattern="^(low|medium|high)$")
class AgentRespondOutput(BaseModel):
    conversation_id:str
    message:MessageOutput
    provider:str
    model:str
