from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .db import is_ready

router = APIRouter(prefix='/api')

@router.get('/health')
def health() -> dict[str, str]:
    return {'status': 'ok'}

@router.get('/ready', response_model=None)
def ready(request: Request) -> JSONResponse:
    ok = is_ready(request.app.state.engine)
    return JSONResponse(status_code=200 if ok else 503, content={'status': 'ready' if ok else 'unavailable'})
