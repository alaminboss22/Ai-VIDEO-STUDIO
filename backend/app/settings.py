from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    app_env:str="development"
    database_url:str="sqlite:///./ai_video_studio.db"
    session_cookie_name:str="ai_video_session"
    session_cookie_secure:bool=False
    session_ttl_hours:int=168
    secret_encryption_key:str=""
    github_token:str=""
    sandbox_enabled:bool=False
    sandbox_image:str="python:3.12-alpine"
    worker_poll_seconds:float=2.0
    google_cloud_project:str=""
    google_cloud_location:str="global"
    forced_alignment_enabled:bool=False
    forced_alignment_language:str="en"
    upload_dir:str="./storage/uploads"
    max_upload_mb:int=30
    cors_origins:list[str]=["http://127.0.0.1:8080","http://localhost:8080"]
    model_config=SettingsConfigDict(env_file=".env",env_file_encoding="utf-8",extra="ignore")
settings=Settings()
