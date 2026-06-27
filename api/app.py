"""
FastAPI Application Factory

Creates and configures the FastAPI application with all routes,
middleware, static file serving, and WebSocket handlers.
"""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pathlib import Path
from typing import Dict

from models.schemas import DubbingJob
from api.routes import health, languages, dubbing
from api import websocket

from utils.logger import pipeline_logger as logger

# ─── In-Memory Job Store ──────────────────────────────────────
# In production, this would be a database (Redis, PostgreSQL, etc.)
jobs_store: Dict[str, DubbingJob] = {}

# ─── Create FastAPI App ───────────────────────────────────────
app = FastAPI(
    title="🎬 Vocal Bridge — AI Video Dubbing",
    description=(
        "A 9-stage AI pipeline that downloads, transcribes, translates, "
        "and dubs video content into multiple languages with voice cloning.\n\n"
        "**Pipeline:** Download → Transcribe → Thumbnails → Describe → "
        "Translate → Re-segment → Speak → Assemble → Subtitle"
    ),
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─── CORS Middleware ──────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── API Routes ───────────────────────────────────────────────
app.include_router(health.router, prefix="/api")
app.include_router(languages.router, prefix="/api")
app.include_router(dubbing.router, prefix="/api")

# ─── WebSocket Route ──────────────────────────────────────────
@app.websocket("/ws/{job_id}")
async def ws_endpoint(ws, job_id: str):
    await websocket.websocket_endpoint(ws, job_id)

# ─── Static Files (Frontend) ─────────────────────────────────
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/css", StaticFiles(directory=str(frontend_dir / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(frontend_dir / "js")), name="js")
    
    # Serve assets if they exist
    assets_dir = frontend_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

# ─── Frontend Routes ─────────────────────────────────────────
@app.get("/", include_in_schema=False)
async def serve_frontend():
    """Serve the main frontend page."""
    index_path = frontend_dir / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "AI Dubbing System API — visit /docs for API documentation"}


# ─── Startup/Shutdown Events ─────────────────────────────────
@app.on_event("startup")
async def startup_event():
    """Initialize resources on startup."""
    from utils.logger import api_logger
    api_logger.info("AI Dubbing System started")
    api_logger.info(f"Frontend: {frontend_dir}")
    
    pass


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup resources on shutdown."""
    from utils.logger import api_logger
    from utils.file_manager import cleanup_old_files
    api_logger.info("🛑 Shutting down AI Dubbing System")
    cleanup_old_files(max_age_hours=1)