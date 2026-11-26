import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .continuations import router as continuation_router
from .db import build_engine
from .e3_pilot import router as e3_pilot_router
from .e3_pilot_contract import IsolatedPilot
from .e3_pilot_transport import load_keys
from .followups import router as followups_router
from .grounded_followups import router as grounded_followups_router
from .identity import router as identity_router
from .identity import valid_trusted_origin
from .image_routes import cleanup_expired
from .image_routes import router as image_router
from .knowledge import router as knowledge_router
from .knowledge_library import router as knowledge_library_router
from .knowledge_questions import router as knowledge_questions_router
from .reports import router as reports_router
from .research import ExplanationService, recover_orphans
from .research import router as research_router
from .research_generation import GenerationServices
from .review_drafts import cleanup_expired as cleanup_review_drafts
from .review_drafts import router as review_drafts_router
from .revision_checks import (
    HARD_SECONDS,
    HEARTBEAT_SECONDS,
    check_work,
    claim,
    complete,
    recover_expired,
    renew,
)
from .revision_checks import router as revision_checks_router
from .revision_history import router as revision_history_router
from .revisions import router as revisions_router
from .routes import router
from .summary_sources import router as summary_sources_router
from .v10_local_routes import router as v10_local_router
from .v10_trial_read import router as v10_trial_read_router


def create_app(
    settings: Settings | None = None,
    *,
    explanation_service: ExplanationService | None = None,
    run_check_worker: bool = True,
    generation_services: GenerationServices | None = None,
    allow_v19_trials: bool = False,
    e3_pilot: IsolatedPilot | None = None,
) -> FastAPI:
    config = settings or Settings.from_env()
    signed_keys = None
    if path := os.environ.get("VISION_E3_PILOT_CONFIG"):
        if e3_pilot is not None or os.environ.get("VISION_LOCAL_HTTP") != "1":
            raise ValueError("E3 query configuration requires the dedicated local application")
        signed_keys = load_keys(Path(path))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        origin = os.environ.get("VISION_TRUSTED_ORIGIN", "")
        local = os.environ.get("VISION_LOCAL_HTTP", "")
        if not valid_trusted_origin(origin, local):
            raise ValueError("Invalid trusted origin")
        app.state.engine = build_engine(config)
        stopping = asyncio.Event()
        pending_threads: set[asyncio.Task] = set()

        async def run_thread(fn, *args, **kwargs):
            task = asyncio.create_task(asyncio.to_thread(fn, *args, **kwargs))
            pending_threads.add(task)

            def finished(done):
                pending_threads.discard(done)
                if not done.cancelled():
                    done.exception()

            task.add_done_callback(finished)
            return await asyncio.shield(task)

        async def wait_or_stop(seconds):
            try:
                await asyncio.wait_for(stopping.wait(), timeout=seconds)
            except TimeoutError:
                pass

        async def review_cleanup_loop():
            while not stopping.is_set():
                try:
                    await run_thread(cleanup_review_drafts, app.state.engine)
                except SQLAlchemyError:
                    pass  # Existing v0.4 routes remain available.
                await wait_or_stop(3600)

        cleanup_task = asyncio.create_task(review_cleanup_loop())

        async def check_consumer():
            while not stopping.is_set():
                try:
                    await run_thread(recover_expired, app.state.engine)
                    if stopping.is_set():
                        break
                    work = await run_thread(claim, app.state.engine)
                    if work:

                        async def heartbeat(work_item):
                            while True:
                                await asyncio.sleep(HEARTBEAT_SECONDS)
                                if not await run_thread(
                                    renew, app.state.engine, work_item
                                ):
                                    return

                        lease_task = asyncio.create_task(heartbeat(work))
                        try:
                            try:
                                issues = await asyncio.wait_for(
                                    run_thread(check_work, app.state.engine, work),
                                    timeout=HARD_SECONDS,
                                )
                            except Exception:  # noqa: BLE001 - any checker failure must be visible and fenced
                                await run_thread(
                                    complete,
                                    app.state.engine,
                                    work,
                                    error="check_failed",
                                )
                            else:
                                await run_thread(
                                    complete, app.state.engine, work, issues=issues
                                )
                        finally:
                            lease_task.cancel()
                            with suppress(asyncio.CancelledError):
                                await lease_task
                except SQLAlchemyError:
                    pass  # Existing routes remain available without 006 or during DB outage.
                await wait_or_stop(1)

        check_task = asyncio.create_task(check_consumer()) if run_check_worker else None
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
            stopping.set()
            tasks = [cleanup_task] + ([check_task] if check_task else [])
            await asyncio.gather(*tasks, return_exceptions=True)
            while pending_threads:
                await asyncio.gather(*tuple(pending_threads), return_exceptions=True)
            app.state.engine.dispose()

    app = FastAPI(lifespan=lifespan)
    app.state.allow_v19_trials = allow_v19_trials is True
    app.state.v27_batch_id = None
    app.state.explanation_service = explanation_service
    app.state.generation_services = generation_services
    app.state.followup_streaming = os.environ.get("VISION_FOLLOWUP_STREAMING", "0") == "1"
    app.state.e3_pilot = e3_pilot
    app.state.e3_query_keys = signed_keys

    @app.middleware("http")
    async def no_store(request: Request, call_next):
        if (
            request.method == "POST"
            and not app.state.allow_v19_trials
            and "/grounded-followups" in request.url.path
            and not request.url.path.endswith("/preview")
            and not (app.state.v27_batch_id and request.url.path.endswith("/grounded-followups"))
        ):
            return JSONResponse(
                {"detail": "本运行环境未开放真实问答试验"},
                status_code=403,
                headers={"Cache-Control": "no-store"},
            )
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
    app.include_router(summary_sources_router)
    app.include_router(followups_router)
    if e3_pilot is not None or signed_keys is not None:
        app.include_router(e3_pilot_router)
    app.include_router(grounded_followups_router)
    app.include_router(knowledge_router)
    app.include_router(knowledge_library_router)
    app.include_router(knowledge_questions_router)
    app.include_router(v10_local_router)
    app.include_router(v10_trial_read_router)
    app.include_router(image_router)
    app.include_router(research_router)
    app.include_router(review_drafts_router)
    app.include_router(revisions_router)
    app.include_router(continuation_router)
    app.include_router(revision_checks_router)
    app.include_router(revision_history_router)
    app.include_router(reports_router)
    return app
