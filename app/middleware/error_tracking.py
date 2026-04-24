"""
Error Tracking Middleware

Captures and tracks errors for monitoring (Sentry integration ready)
"""
import logging
import traceback
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from typing import Callable

logger = logging.getLogger(__name__)


class ErrorTrackingMiddleware(BaseHTTPMiddleware):
    """
    Middleware to track and report errors
    """
    
    def __init__(self, app, sentry_dsn: str = None):
        """
        Initialize error tracking
        
        Args:
            app: FastAPI application
            sentry_dsn: Sentry DSN for error reporting (optional)
        """
        super().__init__(app)
        self.sentry_enabled = False
        
        # Initialize Sentry if DSN provided
        if sentry_dsn:
            try:
                import sentry_sdk
                from sentry_sdk.integrations.fastapi import FastApiIntegration
                from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
                
                sentry_sdk.init(
                    dsn=sentry_dsn,
                    integrations=[
                        FastApiIntegration(),
                        SqlalchemyIntegration(),
                    ],
                    traces_sample_rate=0.1,  # 10% of transactions
                    profiles_sample_rate=0.1,  # 10% of profiles
                )
                
                self.sentry_enabled = True
                logger.info("Sentry error tracking initialized")
                
            except ImportError:
                logger.warning("Sentry SDK not installed. Install with: pip install sentry-sdk")
            except Exception as e:
                logger.error(f"Failed to initialize Sentry: {e}")
    
    async def dispatch(self, request: Request, call_next: Callable):
        """
        Process request and capture errors
        """
        try:
            response = await call_next(request)
            return response
            
        except Exception as e:
            # Log error with full traceback
            error_details = {
                "error_type": type(e).__name__,
                "error_message": str(e),
                "request_method": request.method,
                "request_url": str(request.url),
                "request_id": getattr(request.state, "request_id", None),
                "traceback": traceback.format_exc(),
            }
            
            logger.error(
                f"Unhandled exception: {type(e).__name__}",
                extra=error_details,
                exc_info=True
            )
            
            # Sentry will automatically capture the exception if enabled
            
            # Re-raise to let FastAPI handle it
            raise


def configure_sentry(dsn: str = None):
    """
    Configure Sentry error tracking (optional)
    
    Usage:
        from app.middleware.error_tracking import configure_sentry
        configure_sentry(settings.SENTRY_DSN)
    """
    if not dsn:
        logger.info("Sentry DSN not provided, error tracking disabled")
        return
    
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
        
        sentry_sdk.init(
            dsn=dsn,
            integrations=[
                FastApiIntegration(),
                SqlalchemyIntegration(),
            ],
            traces_sample_rate=0.1,
            profiles_sample_rate=0.1,
            environment="production",
        )
        
        logger.info("Sentry error tracking configured")
        
    except ImportError:
        logger.warning(" Sentry SDK not installed")
    except Exception as e:
        logger.error(f"Failed to configure Sentry: {e}")
