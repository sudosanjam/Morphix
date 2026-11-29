"""Morphix Local Web Application and Server Entrypoint."""

import hmac
import os
import secrets
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.config import config, setup_logging, VERSION, APP_NAME
from app.api.routes import router as api_router
from app.core.errors import OverloadError

logger = setup_logging()

WEB_DIR = Path(__file__).parent / "web"
MORPHIX_CSRF_TOKEN = secrets.token_urlsafe(32)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {APP_NAME} v{VERSION} local server...")
    from app.core.jobs import jobs
    jobs.ensure_running()
    # Clean up stale temporary files from previous sessions
    cleaned = config.clean_temp_files()
    if cleaned > 0:
        logger.info(f"Cleaned {cleaned} stale temporary files.")
    yield
    logger.info(f"Stopping {APP_NAME}...")
    from app.core.jobs import jobs
    jobs.shutdown(wait=True, grace_seconds=30)


app = FastAPI(
    title=APP_NAME,
    version=VERSION,
    description="Universal Offline File Conversion, Optimization, and Processing Suite",
    lifespan=lifespan
)

# Strict localhost CORS
_server_port = config.settings.server_port
app.add_middleware(
    CORSMiddleware,
    allow_origins=[f"http://127.0.0.1:{_server_port}", f"http://localhost:{_server_port}"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.state.csrf_token = MORPHIX_CSRF_TOKEN

# API routes
app.include_router(api_router, prefix="/api")


# No-cache static files for instant hot updates
class NoCacheStaticFiles(StaticFiles):
    def file_response(self, *args, **kwargs) -> FileResponse:
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
        return resp


# Security headers, Host validation, and CSRF middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    path = request.url.path
    is_static = path.startswith(("/css/", "/js/", "/assets/"))

    if not is_static:
        host = request.headers.get("host", "").lower()
        allowed_hosts = {
            f"127.0.0.1:{_server_port}",
            f"localhost:{_server_port}",
            "127.0.0.1",
            "localhost",
            "testserver",
        }
        if host not in allowed_hosts:
            return JSONResponse({"detail": "Invalid Host header"}, status_code=400)

    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        token = request.headers.get("x-morphix-token", "")
        if not token or not hmac.compare_digest(token, MORPHIX_CSRF_TOKEN):
            return JSONResponse({"detail": "Invalid or missing CSRF token"}, status_code=403)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "font-src 'self'; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )
    return response


@app.exception_handler(OverloadError)
async def overload_exception_handler(request: Request, exc: OverloadError):
    return JSONResponse({"detail": exc.message}, status_code=429)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled server error on {request.method} {request.url.path}: {type(exc).__name__}")
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


# Static file serving
if (WEB_DIR / "css").exists():
    app.mount("/css", NoCacheStaticFiles(directory=str(WEB_DIR / "css")), name="css")
if (WEB_DIR / "js").exists():
    app.mount("/js", NoCacheStaticFiles(directory=str(WEB_DIR / "js")), name="js")
if (WEB_DIR / "assets").exists():
    app.mount("/assets", NoCacheStaticFiles(directory=str(WEB_DIR / "assets")), name="assets")


@app.get("/favicon.ico", include_in_schema=False)
async def serve_favicon():
    """Direct root favicon route required for browser bookmarks and tabs."""
    ico_path = WEB_DIR / "assets" / "favicon.ico"
    if not ico_path.exists():
        ico_path = WEB_DIR / "assets" / "morphix.ico"
    if ico_path.exists():
        return FileResponse(str(ico_path), media_type="image/x-icon")
    return HTMLResponse("", status_code=404)


@app.get("/apple-touch-icon.png", include_in_schema=False)
async def serve_apple_touch_icon():
    icon_path = WEB_DIR / "assets" / "apple-touch-icon.png"
    if icon_path.exists():
        return FileResponse(str(icon_path), media_type="image/png")
    return HTMLResponse("", status_code=404)


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = WEB_DIR / "index.html"
    if index_file.exists():
        html = index_file.read_text(encoding="utf-8")
        meta_tag = f'<meta name="morphix-csrf" content="{MORPHIX_CSRF_TOKEN}">'
        if "</head>" in html:
            html = html.replace("</head>", f"  {meta_tag}\n</head>", 1)
        resp = HTMLResponse(html, media_type="text/html")
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
        return resp
    return HTMLResponse("<h1>Morphix</h1><p>Web UI index not found.</p>", status_code=404)
