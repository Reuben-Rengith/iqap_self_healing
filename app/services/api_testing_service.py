"""
API Testing Service

Handles API request capture, replay, and Postman collection import/export.
"""
import asyncio
import logging
import json
import time
from typing import List, Dict, Any, Optional
from datetime import datetime, UTC
from sqlalchemy.orm import Session
import httpx

from app.models.models import ApiSession, ApiRequest, TestRun
from app.schemas.schemas import (
    ApiReplayRequest, ApiReplayResult, ApiReplayResponse,
    PostmanCollectionExport, PostmanCollectionImport
)

logger = logging.getLogger(__name__)


class ApiTestingService:
    """Service for API testing operations"""
    
    @staticmethod
    async def create_session_from_captured_data(
        db: Session,
        test_run_id: int,
        session_name: str,
        api_requests_data: List[Dict[str, Any]],
        environment_data: Optional[Dict[str, Any]] = None
    ) -> ApiSession:
        """
        Create an API session from captured network requests.
        
        Args:
            db: Database session
            test_run_id: Test run ID
            session_name: Name for the API session
            api_requests_data: List of captured API requests
            environment_data: Environment context (cookies, auth, etc.)
            
        Returns:
            Created ApiSession
        """
        try:
            # Extract base URL from first request
            base_url = None
            if api_requests_data:
                first_url = api_requests_data[0].get('request', {}).get('url', '')
                if first_url:
                    from urllib.parse import urlparse
                    parsed = urlparse(first_url)
                    base_url = f"{parsed.scheme}://{parsed.netloc}"
            
            # Create API session
            api_session = ApiSession(
                test_run_id=test_run_id,
                session_name=session_name,
                source_type="captured",
                environment_data=environment_data,
                base_url=base_url,
                description=f"API requests captured from test run {test_run_id}",
                total_requests=len(api_requests_data),
                successful_requests=0,
                failed_requests=0,
                created_by="system"
            )
            
            db.add(api_session)
            db.flush()  # Get session ID
            
            # Create API request records
            successful = 0
            failed = 0
            
            for idx, req_data in enumerate(api_requests_data):
                request = req_data.get('request', {})
                response = req_data.get('response', {})
                
                # Parse request body
                request_body = request.get('post_data')
                request_body_type = None
                if request_body:
                    # Try to detect content type from headers
                    headers = request.get('headers', {})
                    request_body_type = headers.get('content-type', 'application/octet-stream')
                
                # Parse query params from URL
                request_url = request.get('url', '')
                query_params = None
                if '?' in request_url:
                    from urllib.parse import urlparse, parse_qs
                    parsed = urlparse(request_url)
                    query_params = {k: v[0] if len(v) == 1 else v for k, v in parse_qs(parsed.query).items()}
                
                # Determine if request was successful
                status = response.get('status', 0)
                if status and 200 <= status < 400:
                    successful += 1
                elif status:
                    failed += 1
                
                # Create API request record
                api_request = ApiRequest(
                    session_id=api_session.id,
                    test_step_id=req_data.get('test_step_id'),
                    request_method=request.get('method', 'GET'),
                    request_url=request_url,
                    request_headers=request.get('headers'),
                    request_query_params=query_params,
                    request_body=request_body,
                    request_body_type=request_body_type,
                    response_status=status,
                    response_status_text=response.get('status_text'),
                    response_headers=response.get('headers'),
                    response_body=None,  # Response body not captured by default to save space
                    response_body_type=response.get('headers', {}).get('content-type'),
                    response_time_ms=None,  # Not available in current capture
                    resource_type=request.get('resource_type', 'fetch'),
                    timestamp=datetime.fromisoformat(request.get('timestamp')) if request.get('timestamp') else datetime.now(UTC),
                    request_index=idx,
                    is_editable=True,
                    replay_count=0
                )
                
                db.add(api_request)
            
            # Update session counts
            api_session.successful_requests = successful
            api_session.failed_requests = failed
            
            db.commit()
            db.refresh(api_session)
            
            logger.info(f"Created API session {api_session.id} with {len(api_requests_data)} requests")
            return api_session
            
        except Exception as e:
            logger.error(f"Failed to create API session: {e}")
            db.rollback()
            raise
    
    @staticmethod
    async def replay_requests(
        db: Session,
        session_id: int,
        replay_request: ApiReplayRequest
    ) -> ApiReplayResponse:
        """
        Replay API requests with configurable concurrency.
        
        Args:
            db: Database session
            session_id: API session ID
            replay_request: Replay configuration
            
        Returns:
            Replay results
        """
        try:
            # Get session and requests
            session = db.query(ApiSession).filter(ApiSession.id == session_id).first()
            if not session:
                raise ValueError(f"API session {session_id} not found")
            
            requests = db.query(ApiRequest).filter(
                ApiRequest.session_id == session_id,
                ApiRequest.id.in_(replay_request.request_ids)
            ).all()
            
            if not requests:
                raise ValueError("No requests found to replay")
            
            logger.info(f"Replaying {len(requests)} requests with concurrency {replay_request.concurrency}")
            
            # Prepare results
            results: List[ApiReplayResult] = []
            start_time = time.time()
            
            # Create semaphore for concurrency control
            semaphore = asyncio.Semaphore(replay_request.concurrency)
            
            async def replay_single_request(req: ApiRequest) -> ApiReplayResult:
                """Replay a single API request"""
                async with semaphore:
                    try:
                        # Prepare headers
                        headers = dict(req.request_headers or {})
                        
                        # Add custom headers if provided
                        if replay_request.custom_headers:
                            headers.update(replay_request.custom_headers)
                        
                        # Add environment headers if requested
                        if replay_request.use_environment and session.environment_data:
                            env_headers = session.environment_data.get('headers', {})
                            for key, value in env_headers.items():
                                if key.lower() not in [h.lower() for h in headers.keys()]:
                                    headers[key] = value
                        
                        # Execute request
                        request_start = time.time()
                        
                        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                            if req.request_method.upper() == 'GET':
                                response = await client.get(
                                    req.request_url,
                                    headers=headers
                                )
                            elif req.request_method.upper() == 'POST':
                                response = await client.post(
                                    req.request_url,
                                    headers=headers,
                                    content=req.request_body
                                )
                            elif req.request_method.upper() == 'PUT':
                                response = await client.put(
                                    req.request_url,
                                    headers=headers,
                                    content=req.request_body
                                )
                            elif req.request_method.upper() == 'DELETE':
                                response = await client.delete(
                                    req.request_url,
                                    headers=headers
                                )
                            elif req.request_method.upper() == 'PATCH':
                                response = await client.patch(
                                    req.request_url,
                                    headers=headers,
                                    content=req.request_body
                                )
                            else:
                                raise ValueError(f"Unsupported HTTP method: {req.request_method}")
                        
                        request_time = int((time.time() - request_start) * 1000)
                        
                        # Get response body (limit size)
                        response_body = response.text[:10000]  # Limit to 10KB
                        
                        # Update request record
                        req.last_replay_at = datetime.now(UTC)
                        req.last_replay_status = response.status_code
                        req.replay_count += 1
                        
                        return ApiReplayResult(
                            request_id=req.id,
                            success=response.is_success,
                            status_code=response.status_code,
                            response_time_ms=request_time,
                            error_message=None,
                            response_body=response_body
                        )
                        
                    except Exception as e:
                        logger.error(f"Failed to replay request {req.id}: {e}")
                        
                        # Update request record
                        req.last_replay_at = datetime.now(UTC)
                        req.last_replay_status = 0
                        req.replay_count += 1
                        
                        return ApiReplayResult(
                            request_id=req.id,
                            success=False,
                            status_code=None,
                            response_time_ms=0,
                            error_message=str(e),
                            response_body=None
                        )
            
            # Execute all requests
            tasks = [replay_single_request(req) for req in requests]
            results = await asyncio.gather(*tasks)
            
            # Calculate summary
            total_time = int((time.time() - start_time) * 1000)
            successful = sum(1 for r in results if r.success)
            failed = len(results) - successful
            
            # Save changes to database
            db.commit()
            
            logger.info(f"Replay completed: {successful}/{len(results)} successful in {total_time}ms")
            
            return ApiReplayResponse(
                session_id=session_id,
                total_requests=len(results),
                successful=successful,
                failed=failed,
                total_time_ms=total_time,
                results=results
            )
            
        except Exception as e:
            logger.error(f"Failed to replay requests: {e}")
            raise
    
    @staticmethod
    def export_to_postman(
        db: Session,
        session_id: int,
        export_config: PostmanCollectionExport
    ) -> Dict[str, Any]:
        """
        Export API session to Postman collection format (v2.1).
        
        Args:
            db: Database session
            session_id: API session ID
            export_config: Export configuration
            
        Returns:
            Postman collection JSON
        """
        try:
            # Get session and requests
            session = db.query(ApiSession).filter(ApiSession.id == session_id).first()
            if not session:
                raise ValueError(f"API session {session_id} not found")
            
            requests = db.query(ApiRequest).filter(
                ApiRequest.session_id == session_id
            ).order_by(ApiRequest.request_index).all()
            
            # Build Postman collection
            collection = {
                "info": {
                    "name": export_config.collection_name,
                    "description": export_config.collection_description or session.description or "",
                    "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
                    "_postman_id": f"iqap-{session_id}",
                    "updated_at": datetime.now(UTC).isoformat()
                },
                "item": [],
                "variable": []
            }
            
            # Add base URL as variable if available
            if session.base_url:
                collection["variable"].append({
                    "key": "baseUrl",
                    "value": session.base_url,
                    "type": "string"
                })
            
            # Convert requests to Postman format
            for req in requests:
                item = {
                    "name": f"{req.request_method} {req.request_url}",
                    "request": {
                        "method": req.request_method,
                        "header": [],
                        "url": {
                            "raw": req.request_url,
                            "protocol": req.request_url.split("://")[0] if "://" in req.request_url else "https",
                            "host": req.request_url.split("://")[1].split("/")[0].split(":") if "://" in req.request_url else [""],
                            "path": req.request_url.split("://")[1].split("/")[1:] if "://" in req.request_url and "/" in req.request_url.split("://")[1] else []
                        }
                    },
                    "response": []
                }
                
                # Add headers
                if req.request_headers:
                    for key, value in req.request_headers.items():
                        # Skip sensitive headers
                        if key.lower() not in ['cookie', 'authorization', 'x-csrf-token']:
                            item["request"]["header"].append({
                                "key": key,
                                "value": value,
                                "type": "text"
                            })
                
                # Add query params
                if req.request_query_params:
                    item["request"]["url"]["query"] = [
                        {"key": k, "value": str(v)} for k, v in req.request_query_params.items()
                    ]
                
                # Add body
                if req.request_body:
                    item["request"]["body"] = {
                        "mode": "raw",
                        "raw": req.request_body,
                        "options": {
                            "raw": {
                                "language": "json" if "json" in (req.request_body_type or "") else "text"
                            }
                        }
                    }
                
                collection["item"].append(item)
            
            logger.info(f"Exported API session {session_id} to Postman collection with {len(requests)} requests")
            return collection
            
        except Exception as e:
            logger.error(f"Failed to export to Postman: {e}")
            raise
    
    @staticmethod
    def import_from_postman(
        db: Session,
        import_data: PostmanCollectionImport
    ) -> ApiSession:
        """
        Import Postman collection into API session.
        
        Args:
            db: Database session
            import_data: Postman collection import data
            
        Returns:
            Created ApiSession
        """
        try:
            collection = import_data.collection_json
            
            # Extract collection info
            info = collection.get('info', {})
            collection_name = import_data.session_name or info.get('name', 'Imported Collection')
            description = info.get('description', 'Imported from Postman')
            
            # Extract base URL from variables
            base_url = None
            variables = collection.get('variable', [])
            for var in variables:
                if var.get('key') == 'baseUrl':
                    base_url = var.get('value')
                    break
            
            # Create API session
            api_session = ApiSession(
                test_run_id=None,  # Not linked to a test run
                session_name=collection_name,
                source_type="imported",
                environment_data=None,
                base_url=base_url,
                description=description,
                total_requests=0,
                successful_requests=0,
                failed_requests=0,
                created_by=import_data.created_by or "user"
            )
            
            db.add(api_session)
            db.flush()  # Get session ID
            
            # Process collection items
            items = collection.get('item', [])
            request_count = 0
            
            for idx, item in enumerate(items):
                request = item.get('request', {})
                
                # Skip if not a valid request
                if not isinstance(request, dict):
                    continue
                
                # Extract request details
                method = request.get('method', 'GET')
                url_data = request.get('url', {})
                
                # Build URL
                if isinstance(url_data, str):
                    url = url_data
                elif isinstance(url_data, dict):
                    protocol = url_data.get('protocol', 'https')
                    host = url_data.get('host', [])
                    if isinstance(host, list):
                        host = '.'.join(host)
                    path = url_data.get('path', [])
                    if isinstance(path, list):
                        path = '/' + '/'.join(path)
                    url = f"{protocol}://{host}{path}"
                else:
                    continue
                
                # Extract headers
                headers = {}
                for header in request.get('header', []):
                    if isinstance(header, dict):
                        headers[header.get('key', '')] = header.get('value', '')
                
                # Extract query params
                query_params = {}
                if isinstance(url_data, dict):
                    for param in url_data.get('query', []):
                        if isinstance(param, dict):
                            query_params[param.get('key', '')] = param.get('value', '')
                
                # Extract body
                body = None
                body_type = None
                body_data = request.get('body', {})
                if body_data:
                    mode = body_data.get('mode', 'raw')
                    if mode == 'raw':
                        body = body_data.get('raw', '')
                        options = body_data.get('options', {})
                        raw_options = options.get('raw', {})
                        language = raw_options.get('language', 'text')
                        body_type = 'application/json' if language == 'json' else 'text/plain'
                
                # Create API request record
                api_request = ApiRequest(
                    session_id=api_session.id,
                    test_step_id=None,
                    request_method=method,
                    request_url=url,
                    request_headers=headers if headers else None,
                    request_query_params=query_params if query_params else None,
                    request_body=body,
                    request_body_type=body_type,
                    response_status=None,
                    response_status_text=None,
                    response_headers=None,
                    response_body=None,
                    response_body_type=None,
                    response_time_ms=None,
                    resource_type='fetch',
                    request_index=idx,
                    is_editable=True,
                    replay_count=0
                )
                
                db.add(api_request)
                request_count += 1
            
            # Update session counts
            api_session.total_requests = request_count
            
            db.commit()
            db.refresh(api_session)
            
            logger.info(f"Imported Postman collection as API session {api_session.id} with {request_count} requests")
            return api_session
            
        except Exception as e:
            logger.error(f"Failed to import from Postman: {e}")
            db.rollback()
            raise

