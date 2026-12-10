from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.settings import settings


def create_app() -> FastAPI:
    application = FastAPI(
        title="AI Video Studio API",
        version="0.1.0",
        description="API foundation for the AI Video Studio platform.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )

    @application.get("/api/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "ai-video-studio-api", "version": "0.1.0"}

    return application


app = create_app()
