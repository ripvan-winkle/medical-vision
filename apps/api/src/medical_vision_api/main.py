import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .db import build_engine
from .identity import router as identity_router
from .image_routes import cleanup_expired
from .image_routes import router as image_router
from .research import ExplanationService, recover_orphans
from .research import router as research_router
from .review_drafts import cleanup_expired as cleanup_review_drafts
from .review_drafts import router as review_drafts_router
from .routes import router


def create_app(
    settings: Settings | None = None,
    *,
    explanation_service: ExplanationService | None = None,
) -> FastAPI:
    config = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        origin = os.environ.get("VISION_TRUSTED_ORIGIN", "")
        local = os.environ.get("VISION_LOCAL_HTTP", "")
        if local not in ("", "0", "1"):
            raise ValueError("Invalid local HTTP mode")
        if local == "1" and origin != "http://127.0.0.1:15173":
            raise ValueError("Local HTTP mode requires loopback origin")
        parts = urlsplit(origin)
        if (
            not origin
            or parts.path
            or parts.query
            or parts.fragment
            or not parts.hostname
            or parts.username
            or parts.password
            or (
                parts.scheme != "https"
                and not (local == "1" and origin == "http://127.0.0.1:15173")
            )
        ):
            raise ValueError("Invalid trusted origin")
        app.state.engine = build_engine(config)

        async def review_cleanup_loop():
            while True:
                try:
                    await asyncio.to_thread(cleanup_review_drafts, app.state.engine)
                except SQLAlchemyError:
                    pass  # Existing v0.4 routes remain available.
                await asyncio.sleep(3600)

        cleanup_task = asyncio.create_task(review_cleanup_loop())
        try:
            if os.environ.get("VISION_IMAGE_ROOT"):
                cleanup_expired(app.state.engine)
            app.state.research_recovery_pending = True
            try:
                recover_orphans(app.state.engine)
                app.state.research_recovery_pending = False
            except SQLAlchemyError:
                pass  # Keep health available; recover before any run operation.
            yield
        finally:
            cleanup_task.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup_task
            app.state.engine.dispose()

    app = FastAPI(lifespan=lifespan)
    app.state.explanation_service = explanation_service

    @app.middleware("http")
    async def no_store(request: Request, call_next):
        if request.app.state.research_recovery_pending and (
            "/run" in request.url.path or "/research-runs/" in request.url.path
        ):
            try:
                recover_orphans(request.app.state.engine)
                request.app.state.research_recovery_pending = False
            except SQLAlchemyError:
                return JSONResponse(
                    {"detail": "运行服务暂不可用"},
                    status_code=503,
                    headers={"Cache-Control": "no-store"},
                )
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": "请求无效"})

    app.include_router(router)
    app.include_router(identity_router)
    app.include_router(image_router)
    app.include_router(research_router)
    app.include_router(review_drafts_router)
    return app
