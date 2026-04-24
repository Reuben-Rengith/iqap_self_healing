import asyncio
import logging
from typing import Dict, Any, List, Optional, Set
from datetime import datetime, timedelta
from dataclasses import dataclass
from app.agents.communication.message_bus import AgentMessageBus, AgentMessage, MessageType, MessagePriority

logger = logging.getLogger(__name__)


@dataclass
class CollaborationTask:
    """Represents a collaborative task between agents"""
    task_id: str
    name: str
    description: str
    required_agents: List[str]
    participating_agents: Set[str]
    status: str  # pending, in_progress, completed, failed
    created_at: datetime
    completed_at: Optional[datetime] = None
    results: Dict[str, Any] = None
    coordinator: Optional[str] = None


class AgentCollaborationManager:
    """Manages collaboration between agents"""
    
    def __init__(self, message_bus: AgentMessageBus):
        self.message_bus = message_bus
        self.active_collaborations: Dict[str, CollaborationTask] = {}
        self.collaboration_history: List[CollaborationTask] = []
        self._task_counter = 0
    
    def generate_task_id(self) -> str:
        """Generate unique task ID"""
        self._task_counter += 1
        return f"collab_{int(datetime.now().timestamp())}_{self._task_counter}"
    
    async def initiate_collaboration(
        self,
        name: str,
        description: str,
        required_agents: List[str],
        coordinator: str,
        task_data: Dict[str, Any] = None
    ) -> str:
        """Initiate a collaborative task"""
        task_id = self.generate_task_id()
        
        task = CollaborationTask(
            task_id=task_id,
            name=name,
            description=description,
            required_agents=required_agents,
            participating_agents=set(),
            status="pending",
            created_at=datetime.now(),
            coordinator=coordinator,
            results={}
        )
        
        self.active_collaborations[task_id] = task
        
        # Send collaboration invitation to required agents
        invitation_content = {
            "task_id": task_id,
            "task_name": name,
            "description": description,
            "coordinator": coordinator,
            "required_agents": required_agents,
            "task_data": task_data or {},
            "action": "join_collaboration"
        }
        
        for agent_name in required_agents:
            if agent_name != coordinator:
                invitation = AgentMessage(
                    id=self.message_bus.generate_message_id(),
                    sender=coordinator,
                    recipient=agent_name,
                    message_type=MessageType.REQUEST,
                    priority=MessagePriority.HIGH,
                    content=invitation_content,
                    correlation_id=f"collab_invite_{task_id}"
                )
                
                await self.message_bus.send_message(invitation)
        
        logger.info(f"Collaboration task {task_id} initiated by {coordinator}")
        return task_id
    
    async def join_collaboration(self, task_id: str, agent_name: str) -> bool:
        """Agent joins a collaboration task"""
        if task_id not in self.active_collaborations:
            logger.warning(f"Collaboration task {task_id} not found")
            return False
        
        task = self.active_collaborations[task_id]
        
        if agent_name not in task.required_agents:
            logger.warning(f"Agent {agent_name} not required for task {task_id}")
            return False
        
        task.participating_agents.add(agent_name)
        
        # Check if all required agents have joined
        if set(task.required_agents) <= task.participating_agents:
            task.status = "in_progress"
            await self._notify_collaboration_start(task)
        
        logger.info(f"Agent {agent_name} joined collaboration {task_id}")
        return True
    
    async def _notify_collaboration_start(self, task: CollaborationTask):
        """Notify all agents that collaboration is starting"""
        notification_content = {
            "task_id": task.task_id,
            "message": "Collaboration starting - all required agents have joined",
            "participating_agents": list(task.participating_agents),
            "action": "collaboration_start"
        }
        
        for agent_name in task.participating_agents:
            notification = AgentMessage(
                id=self.message_bus.generate_message_id(),
                sender="collaboration_manager",
                recipient=agent_name,
                message_type=MessageType.NOTIFICATION,
                priority=MessagePriority.HIGH,
                content=notification_content
            )
            
            await self.message_bus.send_message(notification)
    
    async def share_results(
        self, 
        task_id: str, 
        agent_name: str, 
        results: Dict[str, Any]
    ) -> bool:
        """Agent shares results with collaboration"""
        if task_id not in self.active_collaborations:
            return False
        
        task = self.active_collaborations[task_id]
        
        if agent_name not in task.participating_agents:
            return False
        
        # Store agent's results
        if not task.results:
            task.results = {}
        task.results[agent_name] = {
            "data": results,
            "timestamp": datetime.now().isoformat()
        }
        
        # Notify other agents about new results
        notification_content = {
            "task_id": task_id,
            "agent": agent_name,
            "results": results,
            "action": "results_shared"
        }
        
        for other_agent in task.participating_agents:
            if other_agent != agent_name:
                notification = AgentMessage(
                    id=self.message_bus.generate_message_id(),
                    sender=agent_name,
                    recipient=other_agent,
                    message_type=MessageType.NOTIFICATION,
                    priority=MessagePriority.NORMAL,
                    content=notification_content
                )
                
                await self.message_bus.send_message(notification)
        
        logger.info(f"Agent {agent_name} shared results for collaboration {task_id}")
        return True
    
    async def complete_collaboration(self, task_id: str, coordinator: str) -> bool:
        """Complete a collaboration task"""
        if task_id not in self.active_collaborations:
            return False
        
        task = self.active_collaborations[task_id]
        
        if task.coordinator != coordinator:
            logger.warning(f"Only coordinator {task.coordinator} can complete task {task_id}")
            return False
        
        task.status = "completed"
        task.completed_at = datetime.now()
        
        # Move to history
        self.collaboration_history.append(task)
        del self.active_collaborations[task_id]
        
        # Keep only last 100 collaborations in history
        if len(self.collaboration_history) > 100:
            self.collaboration_history = self.collaboration_history[-100:]
        
        # Notify all participants
        completion_content = {
            "task_id": task_id,
            "message": "Collaboration completed successfully",
            "final_results": task.results,
            "action": "collaboration_completed"
        }
        
        for agent_name in task.participating_agents:
            notification = AgentMessage(
                id=self.message_bus.generate_message_id(),
                sender="collaboration_manager",
                recipient=agent_name,
                message_type=MessageType.NOTIFICATION,
                priority=MessagePriority.NORMAL,
                content=completion_content
            )
            
            await self.message_bus.send_message(notification)
        
        logger.info(f"Collaboration {task_id} completed by {coordinator}")
        return True
    
    def get_active_collaborations(self, agent_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get active collaborations for an agent or all"""
        collaborations = []
        
        for task in self.active_collaborations.values():
            if agent_name is None or agent_name in task.participating_agents or agent_name in task.required_agents:
                collaborations.append({
                    "task_id": task.task_id,
                    "name": task.name,
                    "description": task.description,
                    "status": task.status,
                    "required_agents": task.required_agents,
                    "participating_agents": list(task.participating_agents),
                    "coordinator": task.coordinator,
                    "created_at": task.created_at.isoformat(),
                    "has_results": bool(task.results)
                })
        
        return collaborations
    
    def get_collaboration_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get collaboration history"""
        history = []
        
        for task in self.collaboration_history[-limit:]:
            history.append({
                "task_id": task.task_id,
                "name": task.name,
                "description": task.description,
                "status": task.status,
                "required_agents": task.required_agents,
                "participating_agents": list(task.participating_agents),
                "coordinator": task.coordinator,
                "created_at": task.created_at.isoformat(),
                "completed_at": task.completed_at.isoformat() if task.completed_at else None,
                "duration": (task.completed_at - task.created_at).total_seconds() if task.completed_at else None,
                "results_count": len(task.results) if task.results else 0
            })
        
        return history
    
    def get_collaboration_statistics(self) -> Dict[str, Any]:
        """Get collaboration statistics"""
        total_collaborations = len(self.collaboration_history) + len(self.active_collaborations)
        completed_collaborations = len(self.collaboration_history)
        active_collaborations = len(self.active_collaborations)
        
        # Agent participation stats
        agent_participation = {}
        for task in self.collaboration_history + list(self.active_collaborations.values()):
            for agent in task.participating_agents:
                agent_participation[agent] = agent_participation.get(agent, 0) + 1
        
        # Average completion time
        completed_tasks = [t for t in self.collaboration_history if t.completed_at]
        avg_completion_time = 0
        if completed_tasks:
            total_time = sum((t.completed_at - t.created_at).total_seconds() for t in completed_tasks)
            avg_completion_time = total_time / len(completed_tasks)
        
        return {
            "total_collaborations": total_collaborations,
            "completed_collaborations": completed_collaborations,
            "active_collaborations": active_collaborations,
            "success_rate": (completed_collaborations / total_collaborations * 100) if total_collaborations > 0 else 0,
            "average_completion_time": avg_completion_time,
            "agent_participation": agent_participation,
            "most_active_agent": max(agent_participation.items(), key=lambda x: x[1])[0] if agent_participation else None
        }
