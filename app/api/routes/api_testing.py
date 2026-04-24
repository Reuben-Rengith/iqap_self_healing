"""
API Testing Routes

Endpoints for API session management, replay, and Postman integration.
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import logging
import json
import io

from app.core.database import get_db
from app.models.models import ApiSession, ApiRequest, TestRun, ApiPerformanceTestResult as ApiPerformanceTestResultModel
from app.schemas.schemas import (
    ApiSessionResponse, ApiSessionWithRequestsResponse, ApiRequestResponse,
    ApiRequestCreate, ApiRequestUpdate, ApiReplayRequest, ApiReplayResponse,
    PostmanCollectionExport, PostmanCollectionImport,
    ApiPerformanceTestConfig, ApiPerformanceTestResult
)
from app.services.api_testing_service import ApiTestingService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/test-runs/{test_run_id}/api-sessions", response_model=List[ApiSessionResponse])
async def get_test_run_api_sessions(
    test_run_id: int,
    db: Session = Depends(get_db)
):
    """Get all API sessions for a test run"""
    try:
        # Verify test run exists
        test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        if not test_run:
            raise HTTPException(status_code=404, detail="Test run not found")
        
        # Get sessions
        sessions = db.query(ApiSession).filter(
            ApiSession.test_run_id == test_run_id
        ).all()
        
        return [ApiSessionResponse.from_orm(session) for session in sessions]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get API sessions for test run {test_run_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api-sessions/{session_id}", response_model=ApiSessionWithRequestsResponse)
async def get_api_session(
    session_id: int,
    limit: int = 100,
    offset: int = 0,
    method: Optional[str] = None,
    status_code: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Get API session with requests (paginated and filterable)"""
    try:
        # Get session
        session = db.query(ApiSession).filter(ApiSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="API session not found")
        
        # Build query for requests
        query = db.query(ApiRequest).filter(ApiRequest.session_id == session_id)
        
        # Apply filters
        if method:
            query = query.filter(ApiRequest.request_method == method.upper())
        if status_code is not None:
            query = query.filter(ApiRequest.response_status == status_code)
        
        # Get total count before pagination
        total_count = query.count()
        
        # Apply pagination
        requests = query.order_by(ApiRequest.request_index).offset(offset).limit(limit).all()
        
        # Convert to response
        session_response = ApiSessionWithRequestsResponse.from_orm(session)
        session_response.api_requests = [ApiRequestResponse.from_orm(req) for req in requests]
        
        # Add pagination metadata in headers (not in response model)
        # Frontend can read from headers
        return session_response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get API session {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api-sessions/{session_id}/replay", response_model=ApiReplayResponse)
async def replay_api_requests(
    session_id: int,
    replay_request: ApiReplayRequest,
    db: Session = Depends(get_db)
):
    """Replay API requests from a session"""
    try:
        # Verify session exists
        session = db.query(ApiSession).filter(ApiSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="API session not found")
        
        # Replay requests
        service = ApiTestingService()
        result = await service.replay_requests(db, session_id, replay_request)
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to replay API requests: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api-sessions/{session_id}/requests/{request_id}/replay")
async def replay_single_api_request(
    session_id: int,
    request_id: int,
    use_environment: bool = True,
    db: Session = Depends(get_db)
):
    """Replay a single API request"""
    try:
        # Verify session and request exist
        session = db.query(ApiSession).filter(ApiSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="API session not found")
        
        request = db.query(ApiRequest).filter(
            ApiRequest.id == request_id,
            ApiRequest.session_id == session_id
        ).first()
        if not request:
            raise HTTPException(status_code=404, detail="API request not found")
        
        # Replay single request
        replay_request = ApiReplayRequest(
            request_ids=[request_id],
            concurrency=1,
            use_environment=use_environment
        )
        
        service = ApiTestingService()
        result = await service.replay_requests(db, session_id, replay_request)
        
        # Return just the single result
        if result.results:
            return result.results[0]
        else:
            raise HTTPException(status_code=500, detail="Replay failed")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to replay API request {request_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/api-sessions/{session_id}/requests/{request_id}", response_model=ApiRequestResponse)
async def update_api_request(
    session_id: int,
    request_id: int,
    request_update: ApiRequestUpdate,
    db: Session = Depends(get_db)
):
    """Update an API request (for editing before replay)"""
    try:
        # Get request
        request = db.query(ApiRequest).filter(
            ApiRequest.id == request_id,
            ApiRequest.session_id == session_id
        ).first()
        if not request:
            raise HTTPException(status_code=404, detail="API request not found")
        
        # Check if editable
        if not request.is_editable:
            raise HTTPException(status_code=400, detail="Request is not editable")
        
        # Update fields
        update_data = request_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(request, field, value)
        
        db.commit()
        db.refresh(request)
        
        return ApiRequestResponse.from_orm(request)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update API request {request_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api-sessions/{session_id}/export/postman")
async def export_to_postman(
    session_id: int,
    export_config: PostmanCollectionExport,
    db: Session = Depends(get_db)
):
    """Export API session as Postman collection"""
    try:
        # Verify session exists
        session = db.query(ApiSession).filter(ApiSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="API session not found")
        
        # Export to Postman format
        service = ApiTestingService()
        collection = service.export_to_postman(db, session_id, export_config)
        
        # Return as downloadable JSON file
        collection_json = json.dumps(collection, indent=2)
        
        return StreamingResponse(
            io.BytesIO(collection_json.encode()),
            media_type="application/json",
            headers={
                "Content-Disposition": f"attachment; filename={export_config.collection_name}.postman_collection.json"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to export to Postman: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api-sessions/import/postman", response_model=ApiSessionResponse)
async def import_from_postman(
    file: UploadFile = File(...),
    session_name: Optional[str] = None,
    created_by: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Import Postman collection as API session"""
    try:
        # Read and parse file
        content = await file.read()
        
        try:
            collection_json = json.loads(content)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid JSON file")
        
        # Validate Postman collection format
        if 'info' not in collection_json or 'item' not in collection_json:
            raise HTTPException(status_code=400, detail="Invalid Postman collection format")
        
        # Import collection
        import_data = PostmanCollectionImport(
            collection_json=collection_json,
            session_name=session_name,
            created_by=created_by
        )
        
        service = ApiTestingService()
        session = service.import_from_postman(db, import_data)
        
        return ApiSessionResponse.from_orm(session)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to import from Postman: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api-sessions", response_model=List[ApiSessionResponse])
async def get_all_api_sessions(
    source_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """Get all API sessions (filterable by source type)"""
    try:
        query = db.query(ApiSession)
        
        if source_type:
            query = query.filter(ApiSession.source_type == source_type)
        
        sessions = query.order_by(ApiSession.created_at.desc()).offset(offset).limit(limit).all()
        
        return [ApiSessionResponse.from_orm(session) for session in sessions]
        
    except Exception as e:
        logger.error(f"Failed to get API sessions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/api-sessions/{session_id}")
async def delete_api_session(
    session_id: int,
    db: Session = Depends(get_db)
):
    """Delete an API session and all related data (requests, performance test results)"""
    try:
        session = db.query(ApiSession).filter(ApiSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="API session not found")
        
        # First, delete all performance test results associated with this session
        performance_results = db.query(ApiPerformanceTestResultModel).filter(
            ApiPerformanceTestResultModel.session_id == session_id
        ).all()
        
        for result in performance_results:
            db.delete(result)
        
        logger.info(f"Deleted {len(performance_results)} performance test results for session {session_id}")
        
        # Then delete the session (cascade will handle API requests)
        db.delete(session)
        db.commit()
        
        return {
            "message": "API session and related data deleted successfully", 
            "session_id": session_id,
            "deleted_performance_results": len(performance_results)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete API session {session_id}: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/api-sessions/{session_id}/performance-test")
async def run_performance_test(
    session_id: int,
    test_config: ApiPerformanceTestConfig,
    db: Session = Depends(get_db)
):
    """
    Run JMeter-like performance test on API requests.
    
    Simulates concurrent users making requests and collects performance metrics:
    - Response times (min, max, avg, median, p95, p99)
    - Throughput (requests per second)
    - Error rate
    """
    try:
        import time
        import asyncio
        import statistics
        from datetime import datetime
        
        # Verify session exists
        session = db.query(ApiSession).filter(ApiSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="API session not found")
        
        # Get requests to test
        requests = db.query(ApiRequest).filter(
            ApiRequest.session_id == session_id,
            ApiRequest.id.in_(test_config.request_ids)
        ).all()
        
        if not requests:
            raise HTTPException(status_code=400, detail="No requests found to test")
        
        logger.info(f"Starting performance test: {test_config.concurrent_users} users, {len(requests)} requests")
        
        # Performance test logic
        all_results = []
        start_time = time.time()
        
        # Calculate how many requests per user
        if test_config.total_requests:
            requests_per_user = test_config.total_requests // test_config.concurrent_users
        else:
            requests_per_user = 10  # Default if duration-based
        
        async def user_session(user_id: int):
            """Simulate a single user making requests"""
            user_results = []
            service = ApiTestingService()
            
            # Staggered start for ramp-up
            if test_config.ramp_up_seconds > 0:
                delay = (user_id / test_config.concurrent_users) * test_config.ramp_up_seconds
                await asyncio.sleep(delay)
            
            # Make requests
            for i in range(requests_per_user):
                # Check duration limit
                if test_config.duration_seconds:
                    if time.time() - start_time >= test_config.duration_seconds:
                        break
                
                # Select request (round-robin)
                req = requests[i % len(requests)]
                
                # Replay request
                replay_req = ApiReplayRequest(
                    request_ids=[req.id],
                    concurrency=1,
                    use_environment=test_config.use_environment
                )
                
                try:
                    result = await service.replay_requests(db, session_id, replay_req)
                    if result.results:
                        user_results.extend(result.results)
                except Exception as e:
                    logger.error(f"Request failed for user {user_id}: {e}")
                
                # Think time between requests
                if test_config.think_time_ms > 0:
                    await asyncio.sleep(test_config.think_time_ms / 1000.0)
            
            return user_results
        
        # Run all user sessions concurrently
        tasks = [user_session(i) for i in range(test_config.concurrent_users)]
        user_results_list = await asyncio.gather(*tasks)
        
        # Flatten results
        for user_results in user_results_list:
            all_results.extend(user_results)
        
        duration_ms = int((time.time() - start_time) * 1000)
        
        # Calculate metrics
        response_times = [r.response_time_ms for r in all_results]
        successful = sum(1 for r in all_results if r.success)
        failed = len(all_results) - successful
        
        # Calculate percentiles
        if response_times:
            sorted_times = sorted(response_times)
            median = statistics.median(sorted_times)
            p95 = sorted_times[int(len(sorted_times) * 0.95)] if len(sorted_times) > 1 else sorted_times[0]
            p99 = sorted_times[int(len(sorted_times) * 0.99)] if len(sorted_times) > 1 else sorted_times[0]
            avg = statistics.mean(response_times)
            min_time = min(response_times)
            max_time = max(response_times)
        else:
            median = p95 = p99 = avg = min_time = max_time = 0
        
        # Calculate throughput
        requests_per_second = (len(all_results) / (duration_ms / 1000.0)) if duration_ms > 0 else 0
        error_rate = (failed / len(all_results) * 100) if all_results else 0
        
        logger.info(f"Performance test completed: {len(all_results)} requests in {duration_ms}ms")
        logger.info(f"   Throughput: {requests_per_second:.2f} req/s, Error rate: {error_rate:.2f}%")
        logger.info(f"   Response times - Avg: {avg:.0f}ms, P95: {p95:.0f}ms, P99: {p99:.0f}ms")
        
        # Create API details mapping for enhanced reporting
        api_details_map = {}
        for req in requests:
            api_details_map[req.id] = {
                "method": req.request_method,
                "url": req.request_url,
                "name": f"{req.request_method} {req.request_url.split('?')[0]}"  # URL without query params
            }
        
        logger.info(f"API details map created with {len(api_details_map)} unique APIs:")
        for req_id, details in api_details_map.items():
            logger.info(f"   Request ID {req_id}: {details['method']} {details['url']}")
        
        # Calculate per-API statistics
        api_stats = {}
        for result in all_results:
            req_id = result.request_id
            if req_id not in api_stats:
                api_stats[req_id] = {
                    "call_count": 0,
                    "success_count": 0,
                    "fail_count": 0,
                    "total_response_time": 0,
                    "response_times": [],
                    "api_details": api_details_map.get(req_id, {
                        "method": "UNKNOWN",
                        "url": "UNKNOWN",
                        "name": "UNKNOWN"
                    })
                }
            
            api_stats[req_id]["call_count"] += 1
            if result.success:
                api_stats[req_id]["success_count"] += 1
            else:
                api_stats[req_id]["fail_count"] += 1
            api_stats[req_id]["total_response_time"] += result.response_time_ms
            api_stats[req_id]["response_times"].append(result.response_time_ms)
        
        logger.info(f"Per-API statistics calculated for {len(api_stats)} unique APIs:")
        
        # Calculate averages and add to stats
        for req_id, stats in api_stats.items():
            stats["avg_response_time"] = round(stats["total_response_time"] / stats["call_count"], 2) if stats["call_count"] > 0 else 0
            stats["min_response_time"] = min(stats["response_times"]) if stats["response_times"] else 0
            stats["max_response_time"] = max(stats["response_times"]) if stats["response_times"] else 0
            stats["success_rate"] = round((stats["success_count"] / stats["call_count"] * 100), 2) if stats["call_count"] > 0 else 0
            
            logger.info(f"   API {req_id} ({stats['api_details']['method']} {stats['api_details']['url']}): {stats['call_count']} calls, {stats['success_rate']}% success")
            
            # Don't store all response_times in DB, just computed stats
            del stats["response_times"]
            del stats["total_response_time"]
        
        # Save performance test results to database
        test_name = f"Performance Test - {session.session_name} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        
        db_performance_result = ApiPerformanceTestResultModel(
            session_id=session_id,
            test_name=test_name,
            concurrent_users=test_config.concurrent_users,
            total_requests_config=test_config.total_requests,
            duration_seconds_config=test_config.duration_seconds,
            ramp_up_seconds=test_config.ramp_up_seconds,
            think_time_ms=test_config.think_time_ms,
            executed_requests=len(all_results),
            successful_requests=successful,
            failed_requests=failed,
            test_duration_ms=duration_ms,
            requests_per_second=round(requests_per_second, 2),
            avg_response_time_ms=round(avg, 2),
            min_response_time_ms=int(min_time),
            max_response_time_ms=int(max_time),
            median_response_time_ms=round(median, 2),
            p95_response_time_ms=round(p95, 2),
            p99_response_time_ms=round(p99, 2),
            error_rate_percent=round(error_rate, 2),
            detailed_results={
                "individual_requests": [{
                    "request_id": r.request_id,
                    "method": api_details_map.get(r.request_id, {}).get("method", "UNKNOWN"),
                    "url": api_details_map.get(r.request_id, {}).get("url", ""),
                    "success": r.success,
                    "status_code": r.status_code,
                    "response_time_ms": r.response_time_ms,
                    "error_message": r.error_message
                } for r in all_results[:100]],  # Store up to 100 detailed results
                "api_statistics": api_stats  # Per-API aggregated stats
            },
            created_by="system"
        )
        
        db.add(db_performance_result)
        db.commit()
        db.refresh(db_performance_result)
        
        logger.info(f"Saved performance test result to database with ID: {db_performance_result.id}")
        
        # Return comprehensive results with detailed statistics
        return {
            "id": db_performance_result.id,
            "session_id": session_id,
            "test_name": test_name,
            "concurrent_users": test_config.concurrent_users,
            "total_requests_config": test_config.total_requests,
            "duration_seconds_config": test_config.duration_seconds,
            "ramp_up_seconds": test_config.ramp_up_seconds,
            "think_time_ms": test_config.think_time_ms,
            "executed_requests": len(all_results),
            "successful_requests": successful,
            "failed_requests": failed,
            "test_duration_ms": duration_ms,
            "requests_per_second": round(requests_per_second, 2),
            "avg_response_time_ms": round(avg, 2),
            "min_response_time_ms": int(min_time),
            "max_response_time_ms": int(max_time),
            "median_response_time_ms": round(median, 2),
            "p95_response_time_ms": round(p95, 2),
            "p99_response_time_ms": round(p99, 2),
            "error_rate_percent": round(error_rate, 2),
            "detailed_results": {
                "individual_requests": [{
                    "request_id": r.request_id,
                    "method": api_details_map.get(r.request_id, {}).get("method", "UNKNOWN"),
                    "url": api_details_map.get(r.request_id, {}).get("url", ""),
                    "success": r.success,
                    "status_code": r.status_code,
                    "response_time_ms": r.response_time_ms,
                    "error_message": r.error_message
                } for r in all_results[:100]],
                "api_statistics": api_stats
            },
            "created_at": db_performance_result.created_at.isoformat() if db_performance_result.created_at else None,
            "created_by": "system"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to run performance test: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/performance-test-results", response_model=List[dict])
async def get_all_performance_test_results(
    limit: int = 100,
    offset: int = 0,
    session_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """
    Get all performance test results with optional filtering.
    
    Returns list of all performance test runs for reporting and analysis.
    """
    try:
        query = db.query(ApiPerformanceTestResultModel)
        
        if session_id:
            query = query.filter(ApiPerformanceTestResultModel.session_id == session_id)
        
        results = query.order_by(ApiPerformanceTestResultModel.created_at.desc()) \
                      .offset(offset) \
                      .limit(limit) \
                      .all()
        
        # Helper function to parse JSON float values from SQLite
        def parse_float(value):
            if value is None:
                return None
            if isinstance(value, (int, float)):
                return float(value)
            return value
        
        return [{
            "id": r.id,
            "session_id": r.session_id,
            "test_name": r.test_name,
            "concurrent_users": r.concurrent_users,
            "total_requests_config": r.total_requests_config,
            "duration_seconds_config": r.duration_seconds_config,
            "ramp_up_seconds": r.ramp_up_seconds,
            "think_time_ms": r.think_time_ms,
            "executed_requests": r.executed_requests,
            "successful_requests": r.successful_requests,
            "failed_requests": r.failed_requests,
            "test_duration_ms": r.test_duration_ms,
            "requests_per_second": parse_float(r.requests_per_second),
            "avg_response_time_ms": parse_float(r.avg_response_time_ms),
            "min_response_time_ms": r.min_response_time_ms,
            "max_response_time_ms": r.max_response_time_ms,
            "median_response_time_ms": parse_float(r.median_response_time_ms),
            "p95_response_time_ms": parse_float(r.p95_response_time_ms),
            "p99_response_time_ms": parse_float(r.p99_response_time_ms),
            "error_rate_percent": parse_float(r.error_rate_percent),
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "created_by": r.created_by,
        } for r in results]
        
    except Exception as e:
        logger.error(f"Failed to get performance test results: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/performance-test-results/{result_id}", response_model=dict)
async def get_performance_test_result(
    result_id: int,
    db: Session = Depends(get_db)
):
    """
    Get detailed performance test result including individual request results.
    """
    try:
        result = db.query(ApiPerformanceTestResultModel).filter(
            ApiPerformanceTestResultModel.id == result_id
        ).first()
        
        if not result:
            raise HTTPException(status_code=404, detail="Performance test result not found")
        
        # Helper function to parse JSON float values from SQLite
        def parse_float(value):
            if value is None:
                return None
            if isinstance(value, (int, float)):
                return float(value)
            return value
        
        return {
            "id": result.id,
            "session_id": result.session_id,
            "test_name": result.test_name,
            "concurrent_users": result.concurrent_users,
            "total_requests_config": result.total_requests_config,
            "duration_seconds_config": result.duration_seconds_config,
            "ramp_up_seconds": result.ramp_up_seconds,
            "think_time_ms": result.think_time_ms,
            "executed_requests": result.executed_requests,
            "successful_requests": result.successful_requests,
            "failed_requests": result.failed_requests,
            "test_duration_ms": result.test_duration_ms,
            "requests_per_second": parse_float(result.requests_per_second),
            "avg_response_time_ms": parse_float(result.avg_response_time_ms),
            "min_response_time_ms": result.min_response_time_ms,
            "max_response_time_ms": result.max_response_time_ms,
            "median_response_time_ms": parse_float(result.median_response_time_ms),
            "p95_response_time_ms": parse_float(result.p95_response_time_ms),
            "p99_response_time_ms": parse_float(result.p99_response_time_ms),
            "error_rate_percent": parse_float(result.error_rate_percent),
            "detailed_results": result.detailed_results,
            "created_at": result.created_at.isoformat() if result.created_at else None,
            "created_by": result.created_by,
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get performance test result: {e}")
        raise HTTPException(status_code=500, detail=str(e))

