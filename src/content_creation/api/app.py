"""FastAPI application factory and middleware configuration."""

import logging
import os
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from content_creation.api.routes.scripts import router as scripts_router
from content_creation.api.routes.topics import router as topics_router
from content_creation.api.routes.workflow import router as workflow_router
from content_creation.api.schemas import ErrorDetail, HealthResponse

logger = logging.getLogger("content_creation.api")


def create_app(include_clipper: bool = True) -> FastAPI:
    """Create and configure the FastAPI application instance.

    include_clipper=False skips mounting (and importing) the clipper router, so
    deployments without ffmpeg/faster-whisper/chromadb available (e.g. a free-tier
    cloud host) never load those dependencies. See app_cloud.py.
    """
    application = FastAPI(
        title="Content Creation Automation API",
        description=(
            "Clean service and API layer on top of typed contracts, ServiceClient, "
            "LangGraph Stages 3-7 human-in-the-loop workflow, and Script Quality Engine."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # Enable CORS for React/Next.js frontend communication.
    # ALLOWED_ORIGINS is a comma-separated list (e.g. "https://my-app.vercel.app");
    # unset or empty defaults to "*" for local development.
    allowed_origins_env = os.environ.get("ALLOWED_ORIGINS", "").strip()
    allowed_origins = (
        [origin.strip() for origin in allowed_origins_env.split(",") if origin.strip()]
        if allowed_origins_env
        else ["*"]
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Health check route
    @application.get(
        "/health",
        response_model=HealthResponse,
        status_code=status.HTTP_200_OK,
        tags=["System"],
        summary="Service health and availability probe",
    )
    def health_check() -> HealthResponse:
        return HealthResponse(
            status="healthy",
            service="content-creation-api",
            version="0.1.0",
            timestamp=datetime.now(timezone.utc).isoformat(),
            clipper_available=include_clipper,
        )

    # Mount routers
    application.include_router(topics_router, prefix="/topics", tags=["Topics"])
    application.include_router(workflow_router, prefix="/workflow", tags=["Workflow"])
    application.include_router(scripts_router, prefix="/scripts", tags=["Scripts"])
    if include_clipper:
        # Imported lazily so environments without ffmpeg/faster-whisper/chromadb
        # (e.g. app_cloud.py on a free-tier host) never need those dependencies.
        from content_creation.api.routes.clipper import router as clipper_router

        application.include_router(clipper_router, prefix="/clipper", tags=["Clipper"])

    # Clean error handlers - never leak unhandled python tracebacks to clients
    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorDetail(
                detail=str(exc.detail), error_type="http_error"
            ).model_dump(),
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=ErrorDetail(
                detail=f"Schema validation error: {exc.errors()}",
                error_type="validation_error",
            ).model_dump(),
        )

    @application.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        logger.warning("ValueError on %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=ErrorDetail(detail=str(exc), error_type="bad_request").model_dump(),
        )

    @application.exception_handler(KeyError)
    async def key_error_handler(request: Request, exc: KeyError) -> JSONResponse:
        logger.warning("KeyError on %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=ErrorDetail(
                detail=f"Resource key not found: {exc}", error_type="not_found"
            ).model_dump(),
        )

    @application.exception_handler(Exception)
    async def generic_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        # Traceback logged safely internally to server logs, but sanitized from client payload
        logger.exception(
            "Internal server error on %s %s: %s", request.method, request.url.path, exc
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorDetail(
                detail="An internal server error occurred while processing the request.",
                error_type="internal_server_error",
            ).model_dump(),
        )

    return application


app = create_app()
