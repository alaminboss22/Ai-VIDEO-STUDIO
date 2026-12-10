from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import Base,engine
from app.routes import auth,workspace,admin
from app.settings import settings
@asynccontextmanager
async def lifespan(application:FastAPI):
    if settings.app_env=="development": Base.metadata.create_all(bind=engine)
    yield
def create_app()->FastAPI:
    application=FastAPI(title="AI Video Studio API",version="0.3.0",lifespan=lifespan)
    application.add_middleware(CORSMiddleware,allow_origins=settings.cors_origins,allow_credentials=True,
        allow_methods=["GET","POST","PUT","PATCH","DELETE"],allow_headers=["Authorization","Content-Type","X-CSRF-Token"])
    @application.get("/api/health",tags=["system"])
    async def health(): return {"status":"ok","service":"ai-video-studio-api","version":"0.3.0"}
    application.include_router(auth.router); application.include_router(workspace.router); application.include_router(admin.router)
    return application
app=create_app()
