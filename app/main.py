from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, Response
import uvicorn
import logging
import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Windows asyncio fix
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from app.core.config import settings
from logging.handlers import RotatingFileHandler
# Routes will be imported during startup for better logging
# WebSocket manager is imported and used in individual route modules

log_path = Path(settings.LOG_DIR) / settings.LOG_FILE
log_path.parent.mkdir(parents=True, exist_ok=True) # Ensure directory exists
with open(log_path, "w") as f:
    f.truncate(0)

# Configure logging: rotating file (optional console) with unified formatter
logger = logging.getLogger()
logger.setLevel(getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))

# Clear existing handlers to avoid duplicates in reload
for h in list(logger.handlers):
    logger.removeHandler(h)

formatter = logging.Formatter(
    fmt='%(asctime)s | %(levelname)s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# File handler with buffering for better performance
file_handler = RotatingFileHandler(
    filename=f"{settings.LOG_DIR}/{settings.LOG_FILE}",
    maxBytes=settings.LOG_MAX_BYTES,
    backupCount=settings.LOG_BACKUP_COUNT,
    encoding='utf-8'
)
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

# Reduce logging noise from third-party libraries during startup
logging.getLogger("watchfiles").setLevel(logging.WARNING)
logging.getLogger("uvicorn.error").setLevel(logging.INFO)
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

if settings.LOG_CONSOLE:
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting AI Test Runner Platform...")
    
    # Step 1: Import routes
    logger.info("Loading API routes...")
    try:
        logger.info("  Importing health routes...")
        from app.api.routes import health
        logger.info("  Importing test_runs routes...")
        from app.api.routes import test_runs
        logger.info("  Importing websocket routes...")
        from app.api.routes import websocket
        logger.info("  Importing test_suites routes...")
        from app.api.routes import test_suites
        logger.info("  Importing visual_regression routes...")
        from app.api.routes import visual_regression
        logger.info("  Importing selenium_tests routes...")
        from app.api.routes import selenium_tests
        logger.info("  Importing root_cause_analysis routes...")
        from app.api.routes import root_cause_analysis
        logger.info("  Importing agents routes...")
        from app.api.routes import agents
        logger.info("  Importing api_testing routes...")
        from app.api.routes import api_testing
        logger.info("  Importing self_healing routes...")
        from app.api.routes import self_healing
        logger.info("  Importing test_modules routes...")
        from app.api.routes import test_modules
        logger.info("  Importing test_suite_groups routes...")
        from app.api.routes import test_suite_groups
        logger.info("  Importing config routes...")
        from app.api.routes import config
        logger.info("All API routes imported successfully")
    except Exception as e:
        logger.error(f"Failed to import API routes: {e}")
        raise
    
    # Step 2: Database initialization
    logger.info("Initializing database...")
    try:
        from app.core.database import ensure_database_initialized
        ensure_database_initialized()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        # Don't fail startup - let it initialize on first use
        logger.warning("Continuing without database initialization")
    
    # Step 3: Register routes
    include_all_routers()
    
    # Step 4: Final setup
    logger.info("Finalizing application setup...")
    logger.info("Application startup complete - Ready to serve requests!")
    yield
    
    # Shutdown
    logger.info("Shutting down...")

app = FastAPI(
    title="AI Test Runner Platform",
    description="AI-powered browser test automation platform",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware — origins from CORS_ORIGINS (comma-separated) or local dev defaults
_default_cors_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
_cors_raw = (settings.CORS_ORIGINS or "").strip()
_cors_allow_origins = (
    [o.strip() for o in _cors_raw.split(",") if o.strip()]
    if _cors_raw
    else _default_cors_origins
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files directory for favicon and other assets
static_dir = Path(__file__).parent.parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Include routers - will be done after startup for better logging
def include_all_routers():
    """Include all routers after they are imported"""
    logger.info("Registering API routes...")
    
    # Import routes (they should already be imported in lifespan)
    from app.api.routes import test_runs, websocket, test_suites, visual_regression, selenium_tests, root_cause_analysis, agents, health, api_testing, self_healing, test_modules, test_suite_groups, config
    
    # Register health endpoints first (critical for monitoring and orchestration)
    app.include_router(health.router, tags=["health"])
    logger.info("  health routes registered")
    
    app.include_router(test_runs.router, prefix="/api", tags=["test-runs"])
    logger.info("  test_runs routes registered")
    
    app.include_router(test_suites.router, prefix="/api", tags=["test-suites"])
    logger.info("  test_suites routes registered")
    
    app.include_router(test_modules.router, prefix="/api", tags=["test-modules"])
    logger.info("  test_modules routes registered")
    
    app.include_router(test_suite_groups.router, prefix="/api", tags=["test-suite-groups"])
    logger.info("  test_suite_groups routes registered")
    
    app.include_router(websocket.router, prefix="/api", tags=["websocket"])
    logger.info("  websocket routes registered")
    
    app.include_router(visual_regression.router, prefix="/api", tags=["visual-regression"])
    logger.info("  visual_regression routes registered")
    
    app.include_router(selenium_tests.router, prefix="/api", tags=["selenium-tests"])
    logger.info("  selenium_tests routes registered")
    
    app.include_router(root_cause_analysis.router, prefix="/api", tags=["root-cause-analysis"])
    logger.info("  root_cause_analysis routes registered")
    
    app.include_router(agents.router, prefix="/api", tags=["agents"])
    logger.info("  agents routes registered")
    
    app.include_router(api_testing.router, prefix="/api", tags=["api-testing"])
    logger.info("  api_testing routes registered")
    
    app.include_router(self_healing.router, prefix="/api", tags=["self-healing"])
    logger.info("  self_healing routes registered")
    
    app.include_router(config.router, prefix="/api", tags=["config"])
    logger.info("  config routes registered")
    
    logger.info("All API routes registered successfully")

# Routers will be registered during startup

# Health check endpoint
@app.get("/")
async def health_check():
    return {
        "status": "healthy",
        "message": "AI Test Runner Platform is running",
        "version": "1.0.0"
    }

@app.get("/favicon.ico")
async def favicon():
    """Serve the application favicon"""
    favicon_path = Path(__file__).parent.parent / "static" / "favicon.svg"
    if favicon_path.exists():
        return FileResponse(favicon_path, media_type="image/svg+xml")
    return Response(status_code=204)

@app.get("/api/debug")
async def debug_endpoint():
    logger.info("DEBUG: Simple endpoint called successfully!")
    return {"message": "Debug endpoint working", "timestamp": "now"}

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.BACKEND_HOST,
        port=settings.BACKEND_PORT,
        reload=settings.DEBUG,
        reload_excludes=["logs/*", "*.log", "uploads/*", "__pycache__/*"],  # Exclude logs and cache from file watching
        log_config=None,          # Disable Uvicorn's default logging
        access_log=False          # Disable access logs to avoid console spam
    )
