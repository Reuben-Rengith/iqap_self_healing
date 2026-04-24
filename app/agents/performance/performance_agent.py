from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from typing import Optional, Dict, Any, List
import logging
import time

from app.agents.base_agent.base_agent import BaseAgent, AgentTool
from app.agents.performance.state import PerformanceState
from app.agents.performance.prompts import (
    performance_analysis_prompt,
    load_testing_prompt,
    optimization_recommendations_prompt
)

logger = logging.getLogger(__name__)


class PerformanceAgent(BaseAgent):
    """
    Performance Testing Agent that specializes in:
    1. Page load time analysis
    2. Resource optimization assessment
    3. Load testing scenarios
    4. Performance bottleneck identification
    5. Optimization recommendations
    """

    def __init__(self, config: dict = None, checkpointer: Optional[MemorySaver] = None):
        super().__init__(config or {})
        self.checkpointer = checkpointer
        self._register_performance_tools()

    @property
    def name(self):
        return "PerformanceAgent"

    @property
    def description(self):
        return "Specialized agent for performance testing, load analysis, and optimization recommendations"

    @property
    def input_schema(self):
        return StateGraph

    @property
    def output_schema(self):
        return StateGraph

    def build_agent(self) -> CompiledStateGraph:
        builder = StateGraph(PerformanceState)

        # Add nodes for performance testing workflow
        builder.add_node("analyze_performance_context", self._analyze_performance_context)
        builder.add_node("measure_baseline_performance", self._measure_baseline_performance)
        builder.add_node("generate_load_tests", self._generate_load_tests)
        builder.add_node("analyze_bottlenecks", self._analyze_bottlenecks)
        builder.add_node("generate_recommendations", self._generate_recommendations)
        builder.add_node("compile_performance_report", self._compile_performance_report)

        # Define edges
        builder.add_edge(START, "analyze_performance_context")
        builder.add_edge("analyze_performance_context", "measure_baseline_performance")
        builder.add_edge("measure_baseline_performance", "generate_load_tests")
        builder.add_edge("generate_load_tests", "analyze_bottlenecks")
        builder.add_edge("analyze_bottlenecks", "generate_recommendations")
        builder.add_edge("generate_recommendations", "compile_performance_report")
        builder.add_edge("compile_performance_report", END)

        return builder.compile(checkpointer=self.checkpointer)

    def _register_performance_tools(self):
        """Register performance-specific tools"""
        
        # Page load time measurement
        load_time_tool = AgentTool(
            name="measure_load_time",
            description="Measure page load time and performance metrics",
            function=self._measure_load_time
        )
        self.tool_registry.register_tool(load_time_tool)

        # Resource analysis tool
        resource_tool = AgentTool(
            name="analyze_resources",
            description="Analyze page resources and their impact on performance",
            function=self._analyze_resources
        )
        self.tool_registry.register_tool(resource_tool)

        # Network analysis tool
        network_tool = AgentTool(
            name="analyze_network",
            description="Analyze network requests and response times",
            function=self._analyze_network
        )
        self.tool_registry.register_tool(network_tool)

        # Memory usage tool
        memory_tool = AgentTool(
            name="analyze_memory_usage",
            description="Analyze memory usage patterns",
            function=self._analyze_memory_usage
        )
        self.tool_registry.register_tool(memory_tool)

    def _analyze_performance_context(self, state: PerformanceState, config) -> Command:
        """Analyze the performance context of the target application"""
        logger.info("Analyzing performance context")
        
        self.memory.store_short_term("analysis_start", time.time())
        
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": performance_analysis_prompt},
            {"role": "user", "content": f"Analyze performance context for: {state.get('target_url', '')}"}
        ])
        
        state["performance_context"] = response.content
        self.memory.store_long_term({
            "action": "performance_context_analysis",
            "target_url": state.get('target_url', ''),
            "context": response.content[:500]
        })
        
        return Command(update=state, goto="measure_baseline_performance")

    def _measure_baseline_performance(self, state: PerformanceState, config) -> Command:
        """Measure baseline performance metrics"""
        logger.info("Measuring baseline performance")
        
        try:
            # Measure load time
            load_time_result = self.use_tool("measure_load_time", 
                                           target_url=state.get('target_url', ''))
            
            # Analyze resources
            resource_result = self.use_tool("analyze_resources", 
                                          target_url=state.get('target_url', ''))
            
            # Analyze network
            network_result = self.use_tool("analyze_network", 
                                         target_url=state.get('target_url', ''))
            
            baseline_metrics = {
                "load_time": load_time_result,
                "resources": resource_result,
                "network": network_result,
                "timestamp": time.time()
            }
            
            state["baseline_metrics"] = baseline_metrics
            
        except Exception as e:
            logger.error(f"Error measuring baseline performance: {e}")
            state["baseline_metrics"] = {"error": str(e)}
        
        return Command(update=state, goto="generate_load_tests")

    def _generate_load_tests(self, state: PerformanceState, config) -> Command:
        """Generate load testing scenarios"""
        logger.info("Generating load tests")
        
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": load_testing_prompt},
            {"role": "user", "content": f"Baseline metrics: {state.get('baseline_metrics', '')}"}
        ])
        
        state["load_tests"] = response.content
        
        return Command(update=state, goto="analyze_bottlenecks")

    def _analyze_bottlenecks(self, state: PerformanceState, config) -> Command:
        """Analyze performance bottlenecks"""
        logger.info("Analyzing performance bottlenecks")
        
        baseline_metrics = state.get('baseline_metrics', {})
        bottlenecks = []
        
        # Analyze load time
        load_time = baseline_metrics.get('load_time', {}).get('total_time', 0)
        if load_time > 3.0:  # 3 seconds threshold
            bottlenecks.append({
                "type": "slow_load_time",
                "value": load_time,
                "severity": "high" if load_time > 5.0 else "medium",
                "description": f"Page load time of {load_time}s exceeds recommended threshold"
            })
        
        # Analyze resource count
        resource_count = baseline_metrics.get('resources', {}).get('total_resources', 0)
        if resource_count > 100:
            bottlenecks.append({
                "type": "too_many_resources",
                "value": resource_count,
                "severity": "medium",
                "description": f"High number of resources ({resource_count}) may impact performance"
            })
        
        # Analyze large resources
        large_resources = baseline_metrics.get('resources', {}).get('large_resources', [])
        if large_resources:
            bottlenecks.append({
                "type": "large_resources",
                "value": len(large_resources),
                "severity": "medium",
                "description": f"Found {len(large_resources)} large resources that could be optimized"
            })
        
        state["bottlenecks"] = bottlenecks
        
        return Command(update=state, goto="generate_recommendations")

    def _generate_recommendations(self, state: PerformanceState, config) -> Command:
        """Generate optimization recommendations"""
        logger.info("Generating optimization recommendations")
        
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": optimization_recommendations_prompt},
            {"role": "user", "content": f"Bottlenecks: {state.get('bottlenecks', '')}"}
        ])
        
        state["recommendations"] = response.content
        
        return Command(update=state, goto="compile_performance_report")

    def _compile_performance_report(self, state: PerformanceState, config) -> Command:
        """Compile comprehensive performance report"""
        logger.info("Compiling performance report")
        
        report = {
            "timestamp": time.time(),
            "target_url": state.get('target_url', ''),
            "performance_context": state.get('performance_context', ''),
            "baseline_metrics": state.get('baseline_metrics', {}),
            "load_tests": state.get('load_tests', ''),
            "bottlenecks": state.get('bottlenecks', []),
            "recommendations": state.get('recommendations', ''),
            "performance_score": self._calculate_performance_score(state)
        }
        
        state["performance_report"] = report
        
        # Store final report in memory
        self.memory.store_long_term({
            "action": "performance_report_completed",
            "target_url": state.get('target_url', ''),
            "performance_score": report["performance_score"],
            "bottlenecks_found": len(state.get('bottlenecks', [])),
            "report_summary": str(report)[:300]
        })
        
        return Command(update=state, goto=END)

    def _calculate_performance_score(self, state: PerformanceState) -> int:
        """Calculate overall performance score (0-100)"""
        score = 100
        bottlenecks = state.get('bottlenecks', [])
        
        for bottleneck in bottlenecks:
            if bottleneck['severity'] == 'high':
                score -= 20
            elif bottleneck['severity'] == 'medium':
                score -= 10
            else:
                score -= 5
        
        return max(0, score)

    # Performance testing tool implementations
    def _measure_load_time(self, target_url: str) -> Dict[str, Any]:
        """Measure page load time"""
        # This is a simplified implementation
        # In production, you'd use tools like Lighthouse, WebPageTest, or Playwright
        return {
            "target_url": target_url,
            "total_time": 2.5,  # Placeholder
            "first_contentful_paint": 1.2,
            "largest_contentful_paint": 2.1,
            "cumulative_layout_shift": 0.1,
            "first_input_delay": 50,
            "time_to_interactive": 2.3
        }

    def _analyze_resources(self, target_url: str) -> Dict[str, Any]:
        """Analyze page resources"""
        return {
            "target_url": target_url,
            "total_resources": 45,  # Placeholder
            "total_size": "2.3MB",
            "javascript_files": 12,
            "css_files": 8,
            "images": 20,
            "fonts": 3,
            "large_resources": [
                {"type": "image", "size": "500KB", "url": "large-image.jpg"},
                {"type": "javascript", "size": "300KB", "url": "bundle.js"}
            ]
        }

    def _analyze_network(self, target_url: str) -> Dict[str, Any]:
        """Analyze network requests"""
        return {
            "target_url": target_url,
            "total_requests": 45,
            "failed_requests": 0,
            "average_response_time": 150,  # ms
            "slowest_requests": [
                {"url": "api/data", "time": 800},
                {"url": "large-image.jpg", "time": 600}
            ],
            "cache_efficiency": 85  # percentage
        }

    def _analyze_memory_usage(self, target_url: str) -> Dict[str, Any]:
        """Analyze memory usage"""
        return {
            "target_url": target_url,
            "heap_size": "25MB",
            "dom_nodes": 1200,
            "event_listeners": 150,
            "memory_leaks_detected": False
        }
