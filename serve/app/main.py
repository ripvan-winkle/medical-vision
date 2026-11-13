from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import Settings
from .db import build_engine
from .routes import router


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings.from_env()
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = build_engine(config)
        try:
            yield
        finally:
            app.state.engine.dispose()
    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    return app
