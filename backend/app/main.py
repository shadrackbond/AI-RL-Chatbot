"""Application factory and process health endpoint."""

from typing import Literal

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import Settings
from app.extraction.api import create_preview_router


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["ccri-chatbot-api"] = "ccri-chatbot-api"


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()
    api = FastAPI(
        title="CCRI Chatbot API",
        version="0.1.0",
        description="Research-centre information assistant API. Health checks process liveness.",
    )
    api.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin).rstrip("/") for origin in config.cors_origins],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Accept", "Content-Type"],
    )
    api.include_router(create_preview_router(config))

    @api.get("/health", response_model=HealthResponse, tags=["health"])
    def health(response: Response) -> HealthResponse:
        response.headers["Cache-Control"] = "no-store"
        return HealthResponse()

    return api


app = create_app()
