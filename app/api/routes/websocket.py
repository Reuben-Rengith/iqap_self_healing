from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import logging

from app.core.database import get_session_local, safe_close_session
from app.models.models import TestRun
from app.services.websocket_manager import WebSocketManager

logger = logging.getLogger(__name__)

router = APIRouter()

# Global WebSocket manager instance
websocket_manager = WebSocketManager()

@router.websocket("/execute/{test_run_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    test_run_id: int,
):
    """WebSocket endpoint for real-time test execution updates"""
    try:
        # Short-lived DB session only — do not hold a connection for the whole run.
        db = get_session_local()()
        try:
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
        finally:
            safe_close_session(db)

        if not test_run:
            await websocket.close(code=4004, reason="Test run not found")
            return

        # Accept connection
        await websocket_manager.connect(websocket, test_run_id)
        logger.info(f"WebSocket connected for test run {test_run_id}")
        
        try:
            # Keep connection alive and handle incoming messages
            while True:
                # Wait for messages from client
                message = await websocket.receive_text()
                logger.debug(f"Received WebSocket message: {message}")
                
                # Handle client messages (if any)
                # For now, we just echo back that we received the message
                await websocket_manager.send_message(
                    test_run_id,
                    "client_message_received",
                    {"message": message}
                )
                
        except WebSocketDisconnect:
            logger.info(f"WebSocket disconnected for test run {test_run_id}")
        except Exception as e:
            logger.error(f"WebSocket error for test run {test_run_id}: {e}")
            await websocket_manager.send_message(
                test_run_id,
                "error",
                {"error": f"WebSocket error: {str(e)}"}
            )
    
    except Exception as e:
        logger.error(f"WebSocket connection error: {e}")
        try:
            await websocket.close(code=4000, reason=str(e))
        except:
            pass
    
    finally:
        # Clean up connection
        websocket_manager.disconnect(websocket, test_run_id)

@router.get("/websocket/status")
async def get_websocket_status():
    """Get WebSocket connection status"""
    active_test_runs = websocket_manager.get_all_active_test_runs()
    
    connection_details = {}
    for test_run_id in active_test_runs:
        connection_details[test_run_id] = websocket_manager.get_active_connections_count(test_run_id)
    
    return {
        "active_test_runs": len(active_test_runs),
        "connection_details": connection_details,
        "total_connections": sum(connection_details.values())
    }
