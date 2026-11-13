from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from src.config.dependency import Container
from src.config.settings import AppSettings
from src.domain.shared.health import IDatabaseProbe

router = APIRouter(tags=["health"])


@router.get("/health")
@inject
async def health(
    settings: AppSettings = Depends(Provide[Container.settings]),
    db: IDatabaseProbe = Depends(Provide[Container.database]),
) -> JSONResponse:
    """Liveness + database reachability. Reports the engine, never the URL."""
    try:
        db_ok = await db.ping()
    except Exception:  # any DB failure means "not ready"
        db_ok = False
    engine = "custom" if settings.DATABASE_URL else settings.DB_BACKEND
    body = {"status": "ok" if db_ok else "degraded", "db": engine, "db_ok": db_ok}
    return JSONResponse(body, status_code=200 if db_ok else 503)
