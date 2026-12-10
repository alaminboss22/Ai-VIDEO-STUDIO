from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import auth, workspace
from app.settings import settings

def create_app() -> FastAPI:
    application = FastAPI(title="AI Video Studio API", version="0.2.0")
    application.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
        allow_credentials=True, allow_methods=["GET","POST","PUT","PATCH","DELETE"],
        allow_headers=["Authorization","Content-Type","X-CSRF-Token"])
    @application.get("/api/health", tags=["system"])
    async def health():
        return {"status":"ok","service":"ai-video-studio-api","version":"0.2.0"}
    application.include_router(auth.router)
    application.include_router(workspace.router)
    return application
app = create_app()
