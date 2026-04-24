"""
Agent Provider

This module provides the AgentProvider class that integrates the multi-agent
system with the existing LLM provider interface.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from app.agents.coordinator import CoordinatorAgent
from app.agents.dom_analysis import DomAnalysisAgent
from app.agents.validation import ValidationAgent
from app.agents.security import SecurityAgent
from app.agents.performance import PerformanceAgent
from app.agents.accessibility import AccessibilityAgent
from app.schemas.schemas import LLMResponse
from app.core.config import settings

# Import new LLM infrastructure
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))
from iqap.infrastructure.ai.interfaces.llm_provider import ILLMProvider as LLMProvider

logger = logging.getLogger(__name__)


class MultiAgentOrchestrator(LLMProvider):
    """
    Enhanced Multi-Agent Orchestrator with modern agent capabilities
    
    This orchestrator manages a comprehensive suite of specialized agents:
    - Coordinator: Routes and manages agent workflow
    - DOM Analysis: Analyzes page structure and generates tests
    - Security: Tests for vulnerabilities and security compliance
    - Performance: Analyzes performance and optimization opportunities
    - Accessibility: Tests WCAG compliance and accessibility features
    - Validation: Validates generated tests and results
    """

    def __init__(self, llm_provider=None):
        self.llm_provider = llm_provider
        self.execution_history = []
        self.agent_performance_metrics = {}
        
        # Initialize all agents
        logger.info("Initializing Enhanced Multi-Agent Orchestrator")
        
        # Core agents with configurable LLMs
        logger.info("Initializing Coordinator Agent...")
        coordinator_config = self._get_agent_config("coordinator")
        self.coordinator_agent = CoordinatorAgent(config=coordinator_config)
        self.coordinator = self.coordinator_agent.build_agent()
        logger.info("Coordinator Agent initialized with multi_agent LLM")
        logger.info(f"Coordinator Agent initialized with {coordinator_config.get('llm_provider', 'default')} LLM")
        
        logger.info("Initializing DOM Analysis Agent...")
        dom_config = self._get_agent_config("dom_analysis")
        self.dom_analysis_agent = DomAnalysisAgent(config=dom_config)
        self.dom_analysis = self.dom_analysis_agent.build_agent()
        logger.info("DOM Analysis Agent initialized with multi_agent LLM")
        
        # Specialized agents with optimized LLM selections
        logger.info("Initializing Security Agent...")
        security_config = self._get_agent_config("security", recommended_provider="claude")
        self.security_agent = SecurityAgent(config=security_config)
        self.security = self.security_agent.build_agent()
        logger.info("Security Agent initialized with multi_agent LLM")
        
        logger.info("Initializing Performance Agent...")
        performance_config = self._get_agent_config("performance", recommended_provider="openai")
        self.performance_agent = PerformanceAgent(config=performance_config)
        self.performance = self.performance_agent.build_agent()
        logger.info("Performance Agent initialized with multi_agent LLM")
        
        logger.info("Initializing Accessibility Agent...")
        accessibility_config = self._get_agent_config("accessibility", recommended_provider="gemini")
        self.accessibility_agent = AccessibilityAgent(config=accessibility_config)
        self.accessibility = self.accessibility_agent.build_agent()
        logger.info("Accessibility Agent initialized with multi_agent LLM")
        
        # Validation agent (optional for now)
        # self.validation_agent = ValidationAgent(config={})
        # self.validation = self.validation_agent.build_agent()
        
        logger.info("Multi-Agent Orchestrator initialized with 5 agents")
        
        # Agent registry for dynamic access
        self.agents = {
            "coordinator": {
                "agent": self.coordinator,
                "instance": self.coordinator_agent,
                "description": "Routes user queries and coordinates agent workflow"
            },
            "dom_analysis": {
                "agent": self.dom_analysis,
                "instance": self.dom_analysis_agent,
                "description": "Analyzes DOM structure and generates test cases"
            },
            "security": {
                "agent": self.security,
                "instance": self.security_agent,
                "description": "Tests security vulnerabilities and compliance"
            },
            "performance": {
                "agent": self.performance,
                "instance": self.performance_agent,
                "description": "Analyzes performance and optimization opportunities"
            },
            "accessibility": {
                "agent": self.accessibility,
                "instance": self.accessibility_agent,
                "description": "Tests accessibility and WCAG compliance"
            }
        }
        
        # Enhanced workflow with intelligent routing
        self.workflow_strategies = {
            "comprehensive": ["coordinator", "dom_analysis", "security", "performance", "accessibility"],
            "security_focused": ["coordinator", "dom_analysis", "security"],
            "performance_focused": ["coordinator", "dom_analysis", "performance"],
            "accessibility_focused": ["coordinator", "dom_analysis", "accessibility"],
            "basic": ["coordinator", "dom_analysis"]
        }

        logger.info(f"Multi-Agent Orchestrator initialized with {len(self.agents)} agents")

    async def generate_test_steps(
        self, prompt: str, target_url: str, page_elements=None, workflow_strategy: str = "basic"
    ) -> LLMResponse:
        """
        Execute intelligent agent workflow based on user query and strategy.
        
        Args:
            prompt: User's natural language query
            target_url: Target URL for testing
            page_elements: Page elements data
            workflow_strategy: Strategy to determine which agents to use
        
        Returns:
            LLMResponse with comprehensive test results
        """
        execution_start = datetime.now()
        
        # Determine workflow strategy based on prompt if not specified
        if workflow_strategy == "basic":
            workflow_strategy = self._determine_workflow_strategy(prompt)
        
        agent_sequence = self.workflow_strategies.get(workflow_strategy, self.workflow_strategies["basic"])
        logger.info(f"Executing workflow strategy: {workflow_strategy} with agents: {agent_sequence}")
        
        # Track execution
        execution_context = {
            "execution_id": f"exec_{int(execution_start.timestamp())}",
            "workflow_strategy": workflow_strategy,
            "agent_sequence": agent_sequence,
            "prompt": prompt,
            "target_url": target_url,
            "start_time": execution_start,
            "results": {}
        }
        
        try:
            # Execute agents in sequence
            current_state = {
                "user_query": prompt,
                "target_url": target_url,
                "page_elements": page_elements,
                "input_type": "user",
                "execution_context": execution_context
            }
            
            for agent_name in agent_sequence:
                if agent_name not in self.agents:
                    logger.warning(f"Agent {agent_name} not found, skipping")
                    continue
                
                agent_start = datetime.now()
                logger.info(f"Executing {agent_name} agent")
                
                try:
                    # Run the agent
                    agent_result = await self._run_agent_async(
                        self.agents[agent_name]["agent"], 
                        current_state.copy()
                    )
                    
                    # Update performance metrics
                    execution_time = (datetime.now() - agent_start).total_seconds()
                    self.agents[agent_name]["instance"].update_performance_metrics(
                        execution_time, True
                    )
                    
                    # Store results and update state for next agent
                    execution_context["results"][agent_name] = agent_result
                    current_state.update(agent_result)
                    
                    # Special handling for coordinator output
                    if agent_name == "coordinator" and "formulated_queries" in agent_result:
                        current_state["formulated_queries"] = agent_result["formulated_queries"]
                    
                    logger.info(f"{agent_name} agent completed in {execution_time:.2f}s")
                    
                except Exception as e:
                    logger.error(f"Error executing {agent_name} agent: {e}")
                    execution_time = (datetime.now() - agent_start).total_seconds()
                    self.agents[agent_name]["instance"].update_performance_metrics(
                        execution_time, False
                    )
                    execution_context["results"][agent_name] = {"error": str(e)}
            
            # Compile final results
            final_result = self._compile_agent_results(execution_context)
            
            # Store execution history
            execution_context["end_time"] = datetime.now()
            execution_context["duration"] = (execution_context["end_time"] - execution_start).total_seconds()
            self.execution_history.append(execution_context)
            
            # Keep only last 50 executions
            if len(self.execution_history) > 50:
                self.execution_history = self.execution_history[-50:]
            
            logger.info(f"Workflow completed in {execution_context['duration']:.2f}s")
            return final_result
            
        except Exception as e:
            logger.error(f"Workflow execution failed: {e}")
            # Return basic DOM analysis result as fallback
            try:
                dom_state = {
                    "user_query": prompt,
                    "target_url": target_url,
                    "page_elements": page_elements,
                }
                dom_result = await self._run_agent_async(self.dom_analysis, dom_state)
                generated_tests = dom_result.get("generated_tests", {})
                
                # Ensure the fallback result has the required structure
                if "steps" not in generated_tests:
                    if "test_steps" in generated_tests:
                        generated_tests["steps"] = generated_tests["test_steps"]
                        del generated_tests["test_steps"]
                    else:
                        generated_tests["steps"] = []
                
                # Validate that we have actual test steps
                if not generated_tests.get("steps"):
                    logger.warning("No test steps generated, creating fallback steps")
                    # Create fallback steps for common testing scenarios
                    if "login" in prompt.lower() or "saucedemo" in target_url.lower():
                        generated_tests["steps"] = [
                            {
                                "action": "goto",
                                "url": target_url,
                                "description": "Navigate to the target page"
                            },
                            {
                                "action": "assert",
                                "selector": "#user-name",
                                "description": "Verify username input field is present"
                            },
                            {
                                "action": "assert",
                                "selector": "#password",
                                "description": "Verify password input field is present"
                            },
                            {
                                "action": "assert",
                                "selector": "#login-button",
                                "description": "Verify login button is present"
                            },
                            {
                                "action": "type",
                                "selector": "#user-name",
                                "value": "standard_user",
                                "description": "Enter valid username"
                            },
                            {
                                "action": "type",
                                "selector": "#password",
                                "value": "secret_sauce",
                                "description": "Enter valid password"
                            },
                            {
                                "action": "click",
                                "selector": "#login-button",
                                "description": "Click the login button"
                            },
                            {
                                "action": "assert_url",
                                "value": "/inventory",
                                "description": "Verify successful login redirect"
                            }
                        ]
                        generated_tests["reasoning"] = "Fallback login test steps generated"
                    else:
                        generated_tests["steps"] = [
                            {
                                "action": "goto",
                                "url": target_url,
                                "description": "Navigate to the target page"
                            },
                            {
                                "action": "assert",
                                "selector": "body",
                                "description": "Verify page loads successfully"
                            }
                        ]
                        generated_tests["reasoning"] = "Basic fallback test steps generated"
                
                return LLMResponse.model_validate(generated_tests)
            except Exception as fallback_error:
                logger.error(f"Fallback execution also failed: {fallback_error}")
                # Return a minimal valid response with basic test steps
                fallback_steps = [
                    {
                        "action": "goto",
                        "url": target_url,
                        "description": "Navigate to the target page"
                    },
                    {
                        "action": "assert",
                        "selector": "body",
                        "description": "Verify page loads successfully"
                    }
                ]
                return LLMResponse(steps=fallback_steps, reasoning=f"Emergency fallback: {str(fallback_error)}")

    async def _run_agent_async(self, agent, state: dict) -> dict:
        """
        Helper to run an agent's compiled graph asynchronously and return the final state.
        """
        compiled = agent
        # If the compiled graph supports async, use it; otherwise, fallback to sync
        if hasattr(compiled, "ainvoke"):
            result = await compiled.ainvoke(state)
        else:
            # Fallback for sync graphs
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, compiled.invoke, state)
        # If result is a tuple (state, ...), return the state
        if isinstance(result, tuple):
            return result[0]
        return result

    def _format_page_elements(self, page_info) -> str:
        """Format page elements for LLM prompt"""
        if not page_info or not page_info.get("elements"):
            return "No elements found on page."

        formatted = f"Page: {page_info.get('title', 'Unknown')} ({page_info.get('url', 'Unknown')})\n\n"

        for i, element in enumerate(page_info["elements"][:20]):  # Limit to 20 elements
            formatted += f"{i + 1}. {element['tag'].upper()}"
            if element.get("text"):
                formatted += f" - Text: '{element['text'][:50]}'"
            if element.get("attributes"):
                attrs = []
                for key, value in element["attributes"].items():
                    if key == "class":
                        attrs.append(f"class='{value[:50]}'")
                    else:
                        attrs.append(f"{key}='{value}'")
                if attrs:
                    formatted += f" - Attributes: {', '.join(attrs)}"
            if element.get("suggested_selectors"):
                formatted += (
                    f" - Selectors: {', '.join(element['suggested_selectors'])}"
                )
            formatted += "\n"

        return formatted
    
    def _determine_workflow_strategy(self, prompt: str) -> str:
        """Intelligently determine workflow strategy based on user prompt"""
        prompt_lower = prompt.lower()
        
        # Security-focused keywords
        security_keywords = ["security", "vulnerability", "sql injection", "xss", "authentication", 
                           "authorization", "csrf", "secure", "hack", "penetration"]
        
        # Performance-focused keywords
        performance_keywords = ["performance", "speed", "load time", "optimization", "slow", 
                              "fast", "memory", "cpu", "bandwidth", "cache"]
        
        # Accessibility-focused keywords
        accessibility_keywords = ["accessibility", "a11y", "wcag", "screen reader", "keyboard", 
                                "contrast", "alt text", "aria", "disability", "inclusive"]
        
        # Count keyword matches
        security_score = sum(1 for keyword in security_keywords if keyword in prompt_lower)
        performance_score = sum(1 for keyword in performance_keywords if keyword in prompt_lower)
        accessibility_score = sum(1 for keyword in accessibility_keywords if keyword in prompt_lower)
        
        # Determine strategy based on highest score
        if security_score > 0 and security_score >= performance_score and security_score >= accessibility_score:
            return "security_focused"
        elif performance_score > 0 and performance_score >= accessibility_score:
            return "performance_focused"
        elif accessibility_score > 0:
            return "accessibility_focused"
        
        # Check for comprehensive testing keywords
        comprehensive_keywords = ["comprehensive", "complete", "full", "all", "everything"]
        if any(keyword in prompt_lower for keyword in comprehensive_keywords):
            return "comprehensive"
        
        return "basic"
    
    def _compile_agent_results(self, execution_context: Dict[str, Any]) -> LLMResponse:
        """Compile results from multiple agents into a unified response"""
        results = execution_context["results"]
        
        # Start with DOM analysis results as base
        base_result = results.get("dom_analysis", {}).get("generated_tests", {})
        
        if not base_result:
            # Fallback to basic structure
            base_result = {
                "steps": [],
                "reasoning": "No test steps generated"
            }
        
        # Ensure the result has the required 'steps' field
        if "steps" not in base_result:
            if "test_steps" in base_result:
                # Handle legacy format
                base_result["steps"] = base_result["test_steps"]
                del base_result["test_steps"]
            else:
                base_result["steps"] = []
        
        # Enhance with specialized agent results
        enhanced_metadata = base_result.get("metadata", {})
        
        # Add security findings
        if "security" in results:
            security_report = results["security"].get("security_report", {})
            enhanced_metadata["security_analysis"] = {
                "compliance_score": security_report.get("compliance_score", "N/A"),
                "vulnerabilities_found": len(security_report.get("validation_results", [])),
                "recommendations": security_report.get("recommendations", [])
            }
        
        # Add performance findings
        if "performance" in results:
            performance_report = results["performance"].get("performance_report", {})
            enhanced_metadata["performance_analysis"] = {
                "performance_score": performance_report.get("performance_score", "N/A"),
                "bottlenecks_found": len(performance_report.get("bottlenecks", [])),
                "load_time": performance_report.get("baseline_metrics", {}).get("load_time", {}).get("total_time", "N/A")
            }
        
        # Add accessibility findings
        if "accessibility" in results:
            accessibility_report = results["accessibility"].get("accessibility_report", {})
            enhanced_metadata["accessibility_analysis"] = {
                "compliance_score": accessibility_report.get("compliance_score", "N/A"),
                "wcag_level": "AA",  # Default assumption
                "issues_found": accessibility_report.get("recommendations", [])
            }
        
        # Add execution metadata
        enhanced_metadata["agent_execution"] = {
            "workflow_strategy": execution_context["workflow_strategy"],
            "agents_used": execution_context["agent_sequence"],
            "execution_duration": execution_context.get("duration", 0),
            "execution_id": execution_context["execution_id"]
        }
        
        # Update the result
        base_result["metadata"] = enhanced_metadata
        
        # Enhance summary with multi-agent insights
        if base_result.get("summary"):
            base_result["summary"] += f"\n\nEnhanced with {len(execution_context['agent_sequence'])} specialized agents using {execution_context['workflow_strategy']} strategy."
        
        return LLMResponse.model_validate(base_result)
    
    def get_orchestrator_status(self) -> Dict[str, Any]:
        """Get comprehensive orchestrator status"""
        agent_statuses = {}
        for name, agent_info in self.agents.items():
            agent_statuses[name] = agent_info["instance"].get_agent_status()
        
        return {
            "total_agents": len(self.agents),
            "workflow_strategies": list(self.workflow_strategies.keys()),
            "execution_history_count": len(self.execution_history),
            "recent_executions": self.execution_history[-5:] if self.execution_history else [],
            "agent_statuses": agent_statuses
        }
    
    def get_agent_performance_summary(self) -> Dict[str, Any]:
        """Get performance summary for all agents"""
        summary = {}
        
        for name, agent_info in self.agents.items():
            metrics = agent_info["instance"].performance_metrics
            summary[name] = {
                "total_executions": metrics["total_executions"],
                "success_rate": (metrics["successful_executions"] / metrics["total_executions"] 
                               if metrics["total_executions"] > 0 else 0),
                "average_execution_time": metrics["average_execution_time"],
                "last_execution_time": metrics["last_execution_time"]
            }
        
        return summary
    
    def _get_agent_config(self, agent_name: str, recommended_provider: str = None) -> Dict[str, Any]:
        """Get configuration for a specific agent with LLM provider selection"""
        config = {}
        
        # Check for agent-specific environment variables
        agent_provider_key = f"{agent_name.upper()}_LLM_PROVIDER"
        agent_model_key = f"{agent_name.upper()}_LLM_MODEL"
        agent_temp_key = f"{agent_name.upper()}_TEMPERATURE"
        
        import os
        
        # Use agent-specific provider if set, otherwise use recommended, otherwise use base provider
        # Try to get from settings first (loaded from .env), then fall back to os.environ
        agent_provider = getattr(settings, agent_provider_key, None) or os.getenv(agent_provider_key)
        if agent_provider:
            config["llm_provider"] = agent_provider
            logger.info(f"Agent {agent_name} configured to use {agent_provider} LLM provider")
        elif recommended_provider and self._is_provider_available(recommended_provider):
            config["llm_provider"] = recommended_provider
            logger.info(f"Agent {agent_name} using recommended provider {recommended_provider}")
        else:
            # If we're in multi_agent mode, use the base provider to avoid recursion
            if settings.LLM_PROVIDER.lower() == "multi_agent":
                config["llm_provider"] = settings.MULTI_AGENT_BASE_PROVIDER
                logger.info(f"Agent {agent_name} falling back to base provider {settings.MULTI_AGENT_BASE_PROVIDER}")
            else:
                config["llm_provider"] = settings.LLM_PROVIDER
                logger.info(f"Agent {agent_name} using global provider {settings.LLM_PROVIDER}")
        
        # Agent-specific model
        agent_model = getattr(settings, agent_model_key, None) or os.getenv(agent_model_key)
        if agent_model:
            config["model_name"] = agent_model
        
        # Agent-specific temperature
        agent_temp = getattr(settings, agent_temp_key, None) or os.getenv(agent_temp_key)
        if agent_temp:
            config["temperature"] = float(agent_temp)
        else:
            # Set optimal temperatures per agent type
            optimal_temps = {
                "coordinator": 0.1,
                "dom_analysis": 0.0,
                "security": 0.0,  # Precise for security analysis
                "performance": 0.2,  # Slightly creative for optimization suggestions
                "accessibility": 0.1  # Mostly precise with some flexibility
            }
            config["temperature"] = optimal_temps.get(agent_name, 0.0)
        
        return config
    
    def _is_provider_available(self, provider: str) -> bool:
        """Check if a provider is available (has API key)"""
        provider_keys = {
            "openai": "OPENAI_API_KEY",
            "claude": "CLAUDE_API_KEY", 
            "gemini": "GEMINI_API_KEY",
            "groq": "GROQ_API_KEY"
        }
        
        import os
        key_name = provider_keys.get(provider.lower())
        return key_name and os.getenv(key_name) is not None
    
    async def generate_completion(self, prompt: str) -> str:
        """
        Generate a text completion for any prompt using the coordinator agent.
        
        This method satisfies the LLMProvider abstract method requirement.
        For general completions, we use the coordinator agent to provide
        intelligent responses.
        
        Args:
            prompt: The input prompt for completion
            
        Returns:
            str: The generated completion text
        """
        try:
            # Use the coordinator agent for general completions
            coordinator = self.agents.get("coordinator")
            if not coordinator:
                return f"Error: Coordinator agent not available. Prompt was: {prompt}"
            
            # Create a simple state for the coordinator
            state = {
                "user_query": prompt,
                "input_type": "completion_request",
                "target_url": "",
                "page_elements": None
            }
            
            # Get completion from coordinator
            result = await coordinator.process(state)
            
            # Extract the text response
            if isinstance(result, dict):
                # Try to get the most relevant text from the result
                if "response" in result:
                    return str(result["response"])
                elif "message" in result:
                    return str(result["message"])
                elif "content" in result:
                    return str(result["content"])
                else:
                    # Return the string representation of the result
                    return str(result)
            else:
                return str(result)
                
        except Exception as e:
            logger.error(f"Error in generate_completion: {e}")
            return f"Error generating completion: {str(e)}"
