"""
Prometheus Metrics Configuration

Provides application metrics for monitoring
"""
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from fastapi import Request, Response
from typing import Callable
import time


# Request metrics
http_requests_total = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

http_request_duration_seconds = Histogram(
    'http_request_duration_seconds',
    'HTTP request duration in seconds',
    ['method', 'endpoint']
)

http_requests_in_progress = Gauge(
    'http_requests_in_progress',
    'Number of HTTP requests in progress',
    ['method', 'endpoint']
)

# Application metrics
test_runs_total = Counter(
    'test_runs_total',
    'Total test runs executed',
    ['status', 'framework']
)

test_steps_total = Counter(
    'test_steps_total',
    'Total test steps executed',
    ['status']
)

test_duration_seconds = Histogram(
    'test_duration_seconds',
    'Test execution duration in seconds',
    ['framework']
)

# Visual regression metrics
visual_regressions_total = Counter(
    'visual_regressions_total',
    'Total visual regressions detected',
    ['status']
)

visual_anomalies_total = Counter(
    'visual_anomalies_total',
    'Total visual anomalies detected',
    ['type']
)

# Database metrics
db_connections_active = Gauge(
    'db_connections_active',
    'Number of active database connections'
)

db_query_duration_seconds = Histogram(
    'db_query_duration_seconds',
    'Database query duration in seconds',
    ['query_type']
)

# LLM metrics
llm_requests_total = Counter(
    'llm_requests_total',
    'Total LLM requests',
    ['provider', 'status']
)

llm_request_duration_seconds = Histogram(
    'llm_request_duration_seconds',
    'LLM request duration in seconds',
    ['provider']
)

llm_tokens_total = Counter(
    'llm_tokens_total',
    'Total LLM tokens used',
    ['provider', 'type']  # type: prompt or completion
)


async def metrics_middleware(request: Request, call_next: Callable) -> Response:
    """
    Middleware to track HTTP request metrics
    """
    method = request.method
    path = request.url.path
    
    # Track in-progress requests
    http_requests_in_progress.labels(method=method, endpoint=path).inc()
    
    # Track request duration
    start_time = time.time()
    
    try:
        response = await call_next(request)
        status = response.status_code
    except Exception as e:
        status = 500
        raise
    finally:
        # Record metrics
        duration = time.time() - start_time
        
        http_requests_total.labels(
            method=method,
            endpoint=path,
            status=status
        ).inc()
        
        http_request_duration_seconds.labels(
            method=method,
            endpoint=path
        ).observe(duration)
        
        http_requests_in_progress.labels(method=method, endpoint=path).dec()
    
    return response


def get_metrics() -> Response:
    """
    Get Prometheus metrics endpoint
    """
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )
