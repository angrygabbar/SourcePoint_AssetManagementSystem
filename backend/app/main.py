import logging
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.api import router
from app.config import get_settings
from app.procurement import router as procurement_router

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("asset_management")

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Independent SourcePoint asset inventory, lifecycle, custody, maintenance, and procurement API.",
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url=None,
)
if settings.parsed_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.parsed_cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "If-Match", "X-Request-ID"],
    )


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id", "")[:100] or str(uuid.uuid4())
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    logger.info(
        "http_request request_id=%s method=%s path=%s status=%s duration_ms=%d",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        int((time.perf_counter() - started) * 1000),
    )
    return response


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    logger.info("integrity_conflict path=%s", request.url.path)
    return JSONResponse(status_code=409, content={"detail": "The requested change conflicts with an existing asset record."})


@app.exception_handler(StaleDataError)
async def stale_data_handler(request: Request, exc: StaleDataError):
    logger.info("stale_update path=%s", request.url.path)
    return JSONResponse(status_code=409, content={"detail": "Asset changed since it was loaded. Refresh and retry."})


@app.get("/")
def service_info():
    return {"service": settings.app_name, "version": "1.0.0", "docs": "/docs" if settings.environment != "production" else None}


@app.get("/console", include_in_schema=False)
def console():
    return FileResponse(Path(__file__).parent / "static" / "console.html", media_type="text/html")


@app.get("/public/console/{token}", include_in_schema=False)
def public_console(token: str):
    return FileResponse(Path(__file__).parent / "static" / "public_asset.html", media_type="text/html")


app.include_router(router)
app.include_router(procurement_router)
