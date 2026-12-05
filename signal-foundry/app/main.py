import logging
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.sessions import SessionMiddleware

from app.config import ROOT, get_settings
from app.routers import admin, public, unsubscribe

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
settings = get_settings()
app = FastAPI(title="SignalFoundry / TenderSignal", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key or secrets.token_urlsafe(48),
    session_cookie="sf_admin",
    same_site="lax",
    https_only=settings.app_env != "development",
    max_age=28800,
)
app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
app.include_router(public.router)
app.include_router(unsubscribe.router)
app.include_router(admin.login_router)
app.include_router(admin.router)


@app.middleware("http")
async def security_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
    try:
        content_length = int(request.headers.get("content-length", "0") or "0")
    except ValueError:
        return PlainTextResponse("Invalid content length", status_code=400)
    if content_length > 2_100_000:
        return PlainTextResponse("Request too large", status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
    )
    if request.url.path.startswith(("/admin", "/unsubscribe")):
        response.headers["Cache-Control"] = "no-store"
    if settings.app_env != "development":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
