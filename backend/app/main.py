"""FastAPI Application Entry Point.

Configures CORS, HTTP security headers, registers API routers under /api/v1,
serves static & GridFS artifacts safely against path traversal, and initializes DB on startup.
"""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from backend.app.api.v1 import admin, auth, cases, compliance, research
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db.init_db import init_db
from backend.app.db.store import get_mongo_store


def _safe_artifact_path(base_dir: Path, file_name: str) -> Path:
    """Resolves a filename strictly inside base_dir, blocking path traversal."""
    safe_name = Path(file_name).name
    if safe_name != file_name or not safe_name or safe_name in (".", ".."):
        raise HTTPException(status_code=400, detail="Invalid artifact filename.")
    base_resolved = base_dir.resolve()
    target = (base_resolved / safe_name).resolve()
    if not target.is_relative_to(base_resolved):
        raise HTTPException(status_code=400, detail="Invalid artifact path.")
    return target


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager for startup and shutdown events."""
    logger.info("Starting up Agentic Document Fraud Detection Framework...")
    init_db()
    logger.info("Database initialized and seed users verified.")
    yield
    logger.info("Shutting down Agentic Document Fraud Detection Framework.")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Multimodal Agentic AI Framework for Explainable Document Fraud Detection and Risk Assessment",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Applies baseline HTTP security headers across all application and API responses."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith(settings.API_V1_STR):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Register API v1 Routers
api_v1_prefix = settings.API_V1_STR
app.include_router(auth.router, prefix=api_v1_prefix)
app.include_router(cases.router, prefix=api_v1_prefix)
app.include_router(admin.router, prefix=api_v1_prefix)
app.include_router(compliance.router, prefix=api_v1_prefix)
app.include_router(research.router, prefix=api_v1_prefix)


@app.get("/static/annotated/{file_name}", include_in_schema=False)
def serve_annotated_artifact(file_name: str):
    local_file = _safe_artifact_path(settings.ANNOTATED_DIR, file_name)
    if local_file.exists():
        return FileResponse(local_file)
    mongo_store = get_mongo_store()
    if mongo_store is not None:
        loaded = mongo_store.read_artifact(local_file.name)
        if loaded:
            return Response(content=loaded[0], media_type=loaded[1])
    raise HTTPException(status_code=404, detail="Annotated overlay not found.")


@app.get("/static/heatmaps/{file_name}", include_in_schema=False)
def serve_heatmap_artifact(file_name: str):
    local_file = _safe_artifact_path(settings.HEATMAP_DIR, file_name)
    if local_file.exists():
        return FileResponse(local_file)
    mongo_store = get_mongo_store()
    if mongo_store is not None:
        loaded = mongo_store.read_artifact(local_file.name)
        if loaded:
            return Response(content=loaded[0], media_type=loaded[1])
    raise HTTPException(status_code=404, detail="ELA heatmap not found.")


# Mount static artifacts directories for UI access
app.mount("/static/annotated", StaticFiles(directory=str(settings.ANNOTATED_DIR)), name="annotated")
app.mount("/static/heatmaps", StaticFiles(directory=str(settings.HEATMAP_DIR)), name="heatmaps")
app.mount("/static/uploads", StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")

samples_dir = settings.BASE_DIR / "dataset" / "samples"
if samples_dir.exists():
    app.mount("/static/samples", StaticFiles(directory=str(samples_dir)), name="samples")

frontend_dir = settings.BASE_DIR / "frontend"
if frontend_dir.exists():
    app.mount("/frontend", StaticFiles(directory=str(frontend_dir)), name="frontend")


@app.get("/", include_in_schema=False)
def serve_index():
    """Serves the primary Single-Page Application (SPA) dashboard."""
    index_file = settings.BASE_DIR / "frontend" / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {
        "service": settings.PROJECT_NAME,
        "message": "Frontend index.html not found. Access API documentation at /docs",
    }


@app.get("/health", tags=["System"])
def health_check():
    """Health check endpoint reporting active storage backend (MongoDB GridFS or SQLite)."""
    mongo_store = get_mongo_store()
    mongo_ok = False
    if mongo_store is not None:
        try:
            mongo_ok = mongo_store.ping()
        except Exception:
            mongo_ok = False
    return {
        "status": "HEALTHY",
        "service": settings.PROJECT_NAME,
        "api_version": "v1",
        "database_backend": "mongodb" if mongo_ok else "sqlite_fallback",
        "gridfs_enabled": mongo_ok,
        "mongodb_db": settings.MONGODB_DB_NAME if mongo_ok else None,
    }
