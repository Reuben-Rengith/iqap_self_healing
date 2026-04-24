"""
Integration example for observability in main.py

Add these imports and configurations to your existing main.py
"""

# ADD THESE IMPORTS at the top of main.py:
"""
from app.core.logging_config import setup_logging
from app.core.metrics import metrics_middleware, get_metrics
from app.middleware.logging_middleware import LoggingMiddleware
from app.middleware.error_tracking import ErrorTrackingMiddleware
from app.api.routes import health
"""

# ADD THIS in the startup event:
"""
@app.on_event("startup")
async def startup_event():
    # Setup structured logging
    setup_logging(
        log_level=settings.LOG_LEVEL,
        log_file="logs/app.log",
        json_format=(settings.ENVIRONMENT == "production")
    )
    
    logger.info("Application starting up...")
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    logger.info(f"Database: {settings.DATABASE_URL.split('@')[-1]}")  # Hide credentials
"""

# ADD THESE MIDDLEWARES after creating the FastAPI app:
"""
# Error tracking middleware (first to catch all errors)
app.add_middleware(
    ErrorTrackingMiddleware,
    sentry_dsn=settings.SENTRY_DSN if hasattr(settings, 'SENTRY_DSN') else None
)

# Logging middleware
app.add_middleware(LoggingMiddleware)

# Metrics middleware
app.middleware("http")(metrics_middleware)
"""

# ADD THESE ROUTES:
"""
# Health check routes
app.include_router(health.router, tags=["health"])

# Metrics endpoint
@app.get("/metrics")
async def metrics():
    '''Prometheus metrics endpoint'''
    return get_metrics()
"""

# EXAMPLE: Using structured logging in your code:
"""
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# Simple logging
logger.info("User logged in")

# Logging with context
logger.info(
    "Test run created",
    extra={
        "user_id": user.id,
        "test_run_id": test_run.id,
        "framework": "playwright"
    }
)

# Logging errors
try:
    # Your code
    pass
except Exception as e:
    logger.error(
        "Test execution failed",
        extra={"test_run_id": test_run.id},
        exc_info=True  # Include stack trace
    )
"""

# EXAMPLE: Recording metrics:
"""
from app.core.metrics import (
    test_runs_total,
    test_duration_seconds,
    visual_regressions_total
)

# Record test run
test_runs_total.labels(status="completed", framework="playwright").inc()

# Record duration
with test_duration_seconds.labels(framework="playwright").time():
    # Your test execution code
    pass

# Record visual regression
visual_regressions_total.labels(status="failed").inc()
"""
