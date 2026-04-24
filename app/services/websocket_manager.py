import json
import logging
from typing import Dict, List, Any
from datetime import datetime, UTC
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from app.schemas.schemas import WebSocketMessage, LogMessage
from app.models.models import ExecutionLog

logger = logging.getLogger(__name__)

class WebSocketManager:
    """Manager for WebSocket connections and broadcasting"""
    
    def __init__(self):
        # Dictionary to store active connections by test run ID
        self.active_connections: Dict[int, List[WebSocket]] = {}
    
    async def connect(self, websocket: WebSocket, test_run_id: int):
        """Accept WebSocket connection and add to active connections"""
        await websocket.accept()
        
        if test_run_id not in self.active_connections:
            self.active_connections[test_run_id] = []
        
        self.active_connections[test_run_id].append(websocket)
        logger.info(f"WebSocket connected for test run {test_run_id}")
        
        # Send initial connection confirmation
        await self.send_message(
            test_run_id, 
            "connection", 
            {"status": "connected", "test_run_id": test_run_id}
        )
    
    def disconnect(self, websocket: WebSocket, test_run_id: int):
        """Remove WebSocket connection"""
        if test_run_id in self.active_connections:
            try:
                self.active_connections[test_run_id].remove(websocket)
                if not self.active_connections[test_run_id]:
                    del self.active_connections[test_run_id]
                logger.info(f"WebSocket disconnected for test run {test_run_id}")
            except ValueError:
                # Connection already removed
                pass
    
    async def send_message(self, test_run_id: int, message_type: str, data: Dict[str, Any]):
        """Send message to all connections for a test run"""
        if test_run_id not in self.active_connections:
            logger.warning(f"No WebSocket connections for test run {test_run_id}. Message type '{message_type}' dropped. Active test runs: {list(self.active_connections.keys())}")
            return
        
        connection_count = len(self.active_connections[test_run_id])
        logger.debug(f"Sending '{message_type}' message to {connection_count} WebSocket(s) for test run {test_run_id}")
        
        message = WebSocketMessage(
            type=message_type,
            data=data,
            timestamp=datetime.now(UTC)
        )
        
        message_json = json.dumps(message.model_dump(), default=str)
        
        # Send to all connections for this test run
        connections_to_remove = []
        for websocket in self.active_connections[test_run_id]:
            try:
                await websocket.send_text(message_json)
                logger.debug(f"Sent '{message_type}' message successfully")
            except Exception as e:
                logger.error(f"Failed to send message to WebSocket: {e}")
                connections_to_remove.append(websocket)
        
        # Remove failed connections
        for websocket in connections_to_remove:
            self.disconnect(websocket, test_run_id)
    
    async def send_log(self, test_run_id: int, level: str, message: str, step_id: int = None, db: Session = None):
        """Send log message and optionally persist to database"""
        log_data = LogMessage(
            level=level,
            message=message,
            step_id=step_id,
            timestamp=datetime.now(UTC)
        )
        
        # Persist to database if session provided
        if db:
            try:
                execution_log = ExecutionLog(
                    test_run_id=test_run_id,
                    test_step_id=step_id,
                    log_level=level,
                    message=message,
                    timestamp=datetime.now(UTC)
                )
                db.add(execution_log)
                db.commit()
            except Exception as e:
                logger.error(f"Failed to persist log to database: {e}")
                # Don't let database errors stop websocket communication
                if db:
                    db.rollback()
        
        await self.send_message(test_run_id, "log", log_data.model_dump())
    
    async def send_status_update(self, test_run_id: int, status: str, details: Dict[str, Any] = None):
        """Send status update"""
        data = {"status": status}
        if details:
            data.update(details)
        
        await self.send_message(test_run_id, "status", data)
    
    async def send_step_update(self, test_run_id: int, step_data: Dict[str, Any]):
        """Send step execution update"""
        await self.send_message(test_run_id, "step_update", step_data)
    
    async def send_screenshot(self, test_run_id: int, screenshot_data: str, step_id: int = None):
        """Send screenshot update"""
        data = {
            "screenshot": screenshot_data,
            "step_id": step_id,
            "timestamp": datetime.now(UTC).isoformat()
        }
        await self.send_message(test_run_id, "screenshot", data)
    
    async def send_error(self, test_run_id: int, error_message: str, step_id: int = None):
        """Send error message"""
        data = {
            "error": error_message,
            "step_id": step_id,
            "timestamp": datetime.now(UTC).isoformat()
        }
        await self.send_message(test_run_id, "error", data)
    
    async def send_completion(self, test_run_id: int, summary: Dict[str, Any]):
        """Send test completion message"""
        await self.send_message(test_run_id, "complete", summary)
    
    async def send_rca_update(self, test_run_id: int, rca_data: Dict[str, Any]):
        """Send root cause analysis update"""
        data = {
            **rca_data,
            "timestamp": datetime.now(UTC).isoformat()
        }
        await self.send_message(test_run_id, "rca_update", data)
    
    def get_active_connections_count(self, test_run_id: int) -> int:
        """Get number of active connections for a test run"""
        return len(self.active_connections.get(test_run_id, []))
    
    def get_all_active_test_runs(self) -> List[int]:
        """Get list of all test run IDs with active connections"""
        return list(self.active_connections.keys())
