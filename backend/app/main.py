from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app import documents, identity, tenancy, search
from app.core.config import get_settings
from app.db import transaction

settings = get_settings()
app = FastAPI(title="Practice Desk API", version="1.0.0")

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
                               "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if request.url.path.startswith("/docs"):
        # Swagger UI loads its assets from a CDN.
        del response.headers["Content-Security-Policy"]
    if settings.app_env == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response
app.include_router(identity.router, prefix=settings.api_v1_prefix)
app.include_router(tenancy.router, prefix=settings.api_v1_prefix)
app.include_router(documents.router, prefix=settings.api_v1_prefix)
app.include_router(search.router, prefix=settings.api_v1_prefix)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "service": settings.app_name}


def check_db():
    with transaction() as db:
        db.run("SELECT 1")


@app.get(f"{settings.api_v1_prefix}/health/dependencies", tags=["health"])
async def dependency_health():
    try:
        await run_in_threadpool(check_db)
        database = "ok"
    except Exception:
        database = "unavailable"
    try:
        from redis.asyncio import Redis
        async with Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2) as redis:
            await redis.ping()
        redis_status = "ok"
    except Exception:
        redis_status = "unavailable"
    overall = "ok" if database == redis_status == "ok" else "degraded"
    return {"status": overall, "dependencies": {"database": database, "redis": redis_status}}

# Built React app (frontend/ -> app/static/app), served on the API origin so cookies stay first-party.
from pathlib import Path
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

static_dir = Path(__file__).parent / "static" / "app"
if (static_dir / "assets").is_dir():
    app.mount("/app/assets", StaticFiles(directory=static_dir / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/app/")


@app.get("/app/{path:path}", include_in_schema=False)
def spa(path: str = ""):
    index = static_dir / "index.html"
    if not index.exists():
        return FileResponse(Path(__file__).parent / "static" / "missing.html")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
