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
