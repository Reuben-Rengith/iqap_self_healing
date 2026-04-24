from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, List, Optional
import logging
from pydantic import BaseModel

from app.agents.agent_provider import MultiAgentOrchestrator

# Import new LLM infrastructure
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))
from iqap.infrastructure.ai import LLMProviderFactory

logger = logging.getLogger(__name__)

router = APIRouter()

# Singleton instance to avoid re-initializing agents on every request
_orchestrator_instance = None

def get_agent_orchestrator():
    """Get the multi-agent orchestrator instance (singleton)"""
    global _orchestrator_instance
    
    if _orchestrator_instance is None:
        logger.info("Creating Multi-Agent Orchestrator singleton...")
        # Use new LLM provider factory
        from app.core.config import settings
        provider = settings.LLM_PROVIDER.lower()
        
        llm_config = {
            "provider": provider,
        }
        
        # Provider-specific API keys and models
        if provider == "groq":
            llm_config["api_key"] = settings.GROQ_API_KEY
            llm_config["model"] = settings.GROQ_MODEL
        elif provider == "openai":
            llm_config["api_key"] = settings.OPENAI_API_KEY
            llm_config["model"] = settings.OPENAI_MODEL
        elif provider == "claude":
            llm_config["api_key"] = settings.CLAUDE_API_KEY
            llm_config["model"] = settings.CLAUDE_MODEL
        elif provider == "gemini":
            llm_config["api_key"] = settings.GEMINI_API_KEY
            llm_config["model"] = settings.GEMINI_MODEL
        
        # Add SSL/proxy configuration (for corporate networks)
        if settings.HTTP_PROXY:
            llm_config["http_proxy"] = settings.HTTP_PROXY
        if settings.HTTPS_PROXY:
            llm_config["https_proxy"] = settings.HTTPS_PROXY
        if settings.NO_PROXY:
            llm_config["no_proxy"] = settings.NO_PROXY
        if settings.SSL_CERT_FILE:
            llm_config["ssl_cert_file"] = settings.SSL_CERT_FILE
        
        # Handle SSL verification (convert string "true"/"false" to boolean)
        ssl_verify_str = settings.SSL_VERIFY.lower()
        llm_config["ssl_verify"] = ssl_verify_str != "false"
        
        llm_provider = LLMProviderFactory.create_from_config(llm_config)
        
        # Create orchestrator once and cache it
        _orchestrator_instance = MultiAgentOrchestrator(llm_provider=llm_provider)
        logger.info("Multi-Agent Orchestrator singleton created and cached")
    
    return _orchestrator_instance

@router.get("/agents/status")
async def get_agents_status(orchestrator: MultiAgentOrchestrator = Depends(get_agent_orchestrator)):
    """Get comprehensive status of all agents"""
    try:
        status = orchestrator.get_orchestrator_status()
        return {
            "status": "success",
            "data": status
        }
    except Exception as e:
        logger.error(f"Error getting agent status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/agents/performance")
async def get_agents_performance(orchestrator: MultiAgentOrchestrator = Depends(get_agent_orchestrator)):
    """Get performance metrics for all agents"""
    try:
        performance = orchestrator.get_agent_performance_summary()
        return {
            "status": "success",
            "data": performance
        }
    except Exception as e:
        logger.error(f"Error getting agent performance: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/agents/{agent_name}/status")
async def get_agent_status(
    agent_name: str, 
    orchestrator: MultiAgentOrchestrator = Depends(get_agent_orchestrator)
):
    """Get status of a specific agent"""
    try:
        if agent_name not in orchestrator.agents:
            raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")
        
        agent_instance = orchestrator.agents[agent_name]["instance"]
        status = agent_instance.get_agent_status()
        
        return {
            "status": "success",
            "data": status
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting status for agent {agent_name}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/agents/{agent_name}/reflect")
async def trigger_agent_reflection(
    agent_name: str,
    orchestrator: MultiAgentOrchestrator = Depends(get_agent_orchestrator)
):
    """Trigger self-reflection for a specific agent"""
    try:
        if agent_name not in orchestrator.agents:
            raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")
        
        agent_instance = orchestrator.agents[agent_name]["instance"]
        reflection = agent_instance.reflect_on_performance()
        
        return {
            "status": "success",
            "data": {
                "agent": agent_name,
                "reflection": reflection
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error triggering reflection for agent {agent_name}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/agents/workflows")
async def get_workflow_strategies(orchestrator: MultiAgentOrchestrator = Depends(get_agent_orchestrator)):
    """Get available workflow strategies"""
    try:
        strategies = {}
        for strategy_name, agent_sequence in orchestrator.workflow_strategies.items():
            strategies[strategy_name] = {
                "agents": agent_sequence,
                "description": _get_strategy_description(strategy_name)
            }
        
        return {
            "status": "success",
            "data": strategies
        }
    except Exception as e:
        logger.error(f"Error getting workflow strategies: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/agents/execution-history")
async def get_execution_history(
    limit: int = 10,
    orchestrator: MultiAgentOrchestrator = Depends(get_agent_orchestrator)
):
    """Get recent execution history"""
    try:
        history = orchestrator.execution_history[-limit:] if orchestrator.execution_history else []
        
        # Clean up history for API response (remove large objects)
        cleaned_history = []
        for execution in history:
            cleaned_execution = {
                "execution_id": execution["execution_id"],
                "workflow_strategy": execution["workflow_strategy"],
                "agent_sequence": execution["agent_sequence"],
                "start_time": execution["start_time"].isoformat(),
                "end_time": execution.get("end_time", {}).isoformat() if execution.get("end_time") else None,
                "duration": execution.get("duration", 0),
                "target_url": execution["target_url"],
                "agents_executed": list(execution["results"].keys()),
                "success": all("error" not in result for result in execution["results"].values())
            }
            cleaned_history.append(cleaned_execution)
        
        return {
            "status": "success",
            "data": cleaned_history
        }
    except Exception as e:
        logger.error(f"Error getting execution history: {e}")
        raise HTTPException(status_code=500, detail=str(e))

class WorkflowTestRequest(BaseModel):
    strategy: str
    test_prompt: str = "Test the login functionality"
    test_url: str = "https://example.com"

@router.post("/agents/test-workflow")
async def test_workflow_strategy(
    request: WorkflowTestRequest,
    orchestrator: MultiAgentOrchestrator = Depends(get_agent_orchestrator)
):
    """Test a specific workflow strategy"""
    try:
        if request.strategy not in orchestrator.workflow_strategies:
            raise HTTPException(status_code=404, detail=f"Workflow strategy '{request.strategy}' not found")
        
        # Execute the workflow with the test parameters
        result = await orchestrator.generate_test_steps(
            prompt=request.test_prompt,
            target_url=request.test_url,
            workflow_strategy=request.strategy
        )
        
        return {
            "status": "success",
            "data": {
                "strategy_used": request.strategy,
                "test_prompt": request.test_prompt,
                "test_url": request.test_url,
                "result_summary": result.summary if hasattr(result, 'summary') else "Test completed",
                "metadata": result.metadata if hasattr(result, 'metadata') else {}
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error testing workflow strategy {request.strategy}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

def _get_strategy_description(strategy_name: str) -> str:
    """Get description for workflow strategy"""
    descriptions = {
        "comprehensive": "Full analysis using all available agents for complete testing coverage",
        "security_focused": "Security-focused testing with vulnerability assessment and compliance checks",
        "performance_focused": "Performance analysis with load testing and optimization recommendations", 
        "accessibility_focused": "Accessibility testing with WCAG compliance and inclusive design validation",
        "basic": "Basic DOM analysis and test generation without specialized testing"
    }
    return descriptions.get(strategy_name, "Custom workflow strategy")
