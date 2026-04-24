import asyncio
import logging
from typing import Dict, Any, List, Optional, Callable
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class MessageType(Enum):
    """Types of messages agents can send"""
    REQUEST = "request"
    RESPONSE = "response"
    NOTIFICATION = "notification"
    BROADCAST = "broadcast"
    ERROR = "error"


class MessagePriority(Enum):
    """Message priority levels"""
    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4


@dataclass
class AgentMessage:
    """Message structure for inter-agent communication"""
    id: str
    sender: str
    recipient: str  # Can be specific agent or "all" for broadcast
    message_type: MessageType
    priority: MessagePriority
    content: Dict[str, Any]
    timestamp: datetime = field(default_factory=datetime.now)
    correlation_id: Optional[str] = None  # For request-response pairs
    expires_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert message to dictionary"""
        return {
            "id": self.id,
            "sender": self.sender,
            "recipient": self.recipient,
            "message_type": self.message_type.value,
            "priority": self.priority.value,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "correlation_id": self.correlation_id,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None
        }


class AgentMessageBus:
    """Message bus for inter-agent communication"""
    
    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}
        self.message_history: List[AgentMessage] = []
        self.pending_responses: Dict[str, AgentMessage] = {}
        self._message_counter = 0
        self._lock = asyncio.Lock()
    
    def generate_message_id(self) -> str:
        """Generate unique message ID"""
        self._message_counter += 1
        return f"msg_{int(datetime.now().timestamp())}_{self._message_counter}"
    
    def subscribe(self, agent_name: str, callback: Callable[[AgentMessage], None]):
        """Subscribe agent to receive messages"""
        if agent_name not in self.subscribers:
            self.subscribers[agent_name] = []
        self.subscribers[agent_name].append(callback)
        logger.info(f"Agent {agent_name} subscribed to message bus")
    
    def unsubscribe(self, agent_name: str, callback: Callable[[AgentMessage], None]):
        """Unsubscribe agent from messages"""
        if agent_name in self.subscribers:
            try:
                self.subscribers[agent_name].remove(callback)
                if not self.subscribers[agent_name]:
                    del self.subscribers[agent_name]
                logger.info(f"Agent {agent_name} unsubscribed from message bus")
            except ValueError:
                pass
    
    async def send_message(self, message: AgentMessage) -> bool:
        """Send message to recipient(s)"""
        async with self._lock:
            try:
                # Store message in history
                self.message_history.append(message)
                
                # Keep only last 1000 messages
                if len(self.message_history) > 1000:
                    self.message_history = self.message_history[-1000:]
                
                # Deliver message
                if message.recipient == "all":
                    # Broadcast to all subscribers
                    delivered = 0
                    for agent_name, callbacks in self.subscribers.items():
                        if agent_name != message.sender:  # Don't send to sender
                            for callback in callbacks:
                                try:
                                    callback(message)
                                    delivered += 1
                                except Exception as e:
                                    logger.error(f"Error delivering message to {agent_name}: {e}")
                    
                    logger.info(f"Broadcast message {message.id} delivered to {delivered} agents")
                    return delivered > 0
                
                else:
                    # Send to specific recipient
                    if message.recipient in self.subscribers:
                        delivered = 0
                        for callback in self.subscribers[message.recipient]:
                            try:
                                callback(message)
                                delivered += 1
                            except Exception as e:
                                logger.error(f"Error delivering message to {message.recipient}: {e}")
                        
                        logger.info(f"Message {message.id} delivered to {message.recipient}")
                        return delivered > 0
                    else:
                        logger.warning(f"Recipient {message.recipient} not found")
                        return False
                
            except Exception as e:
                logger.error(f"Error sending message {message.id}: {e}")
                return False
    
    async def send_request(
        self, 
        sender: str, 
        recipient: str, 
        content: Dict[str, Any],
        timeout: int = 30
    ) -> Optional[AgentMessage]:
        """Send request and wait for response"""
        message_id = self.generate_message_id()
        correlation_id = f"req_{message_id}"
        
        request = AgentMessage(
            id=message_id,
            sender=sender,
            recipient=recipient,
            message_type=MessageType.REQUEST,
            priority=MessagePriority.NORMAL,
            content=content,
            correlation_id=correlation_id
        )
        
        # Send request
        if await self.send_message(request):
            # Wait for response
            try:
                response = await asyncio.wait_for(
                    self._wait_for_response(correlation_id),
                    timeout=timeout
                )
                return response
            except asyncio.TimeoutError:
                logger.warning(f"Request {correlation_id} timed out")
                return None
        
        return None
    
    async def send_response(
        self, 
        sender: str, 
        original_message: AgentMessage, 
        content: Dict[str, Any]
    ) -> bool:
        """Send response to a request"""
        response = AgentMessage(
            id=self.generate_message_id(),
            sender=sender,
            recipient=original_message.sender,
            message_type=MessageType.RESPONSE,
            priority=original_message.priority,
            content=content,
            correlation_id=original_message.correlation_id
        )
        
        return await self.send_message(response)
    
    async def _wait_for_response(self, correlation_id: str) -> AgentMessage:
        """Wait for response with specific correlation ID"""
        while True:
            # Check if response arrived
            for message in reversed(self.message_history[-50:]):  # Check recent messages
                if (message.message_type == MessageType.RESPONSE and 
                    message.correlation_id == correlation_id):
                    return message
            
            await asyncio.sleep(0.1)  # Small delay before checking again
    
    def get_message_history(
        self, 
        agent_name: Optional[str] = None, 
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get message history for an agent or all messages"""
        messages = self.message_history[-limit:]
        
        if agent_name:
            messages = [
                msg for msg in messages 
                if msg.sender == agent_name or msg.recipient == agent_name or msg.recipient == "all"
            ]
        
        return [msg.to_dict() for msg in messages]
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get message bus statistics"""
        total_messages = len(self.message_history)
        
        # Count by message type
        type_counts = {}
        for msg in self.message_history[-100:]:  # Last 100 messages
            msg_type = msg.message_type.value
            type_counts[msg_type] = type_counts.get(msg_type, 0) + 1
        
        # Count by agent
        agent_counts = {}
        for msg in self.message_history[-100:]:
            agent_counts[msg.sender] = agent_counts.get(msg.sender, 0) + 1
        
        return {
            "total_messages": total_messages,
            "active_subscribers": len(self.subscribers),
            "message_types": type_counts,
            "agent_activity": agent_counts,
            "pending_responses": len(self.pending_responses)
        }
