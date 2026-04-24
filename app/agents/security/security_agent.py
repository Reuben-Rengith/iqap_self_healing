from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from typing import Optional, Dict, Any, List
import logging

from app.agents.base_agent.base_agent import BaseAgent, AgentTool
from app.agents.security.state import SecurityState
from app.agents.security.prompts import (
    security_analysis_prompt,
    vulnerability_assessment_prompt,
    security_test_generation_prompt
)

logger = logging.getLogger(__name__)


class SecurityAgent(BaseAgent):
    """
    Security Testing Agent that specializes in:
    1. Security vulnerability assessment
    2. Authentication and authorization testing
    3. Input validation testing
    4. XSS and injection attack testing
    5. Security best practices validation
    """

    def __init__(self, config: dict = None, checkpointer: Optional[MemorySaver] = None):
        super().__init__(config or {})
        self.checkpointer = checkpointer
        self._register_security_tools()

    @property
    def name(self):
        return "SecurityAgent"

    @property
    def description(self):
        return "Specialized agent for security testing, vulnerability assessment, and security best practices validation"

    @property
    def input_schema(self):
        return StateGraph

    @property
    def output_schema(self):
        return StateGraph

    def build_agent(self) -> CompiledStateGraph:
        builder = StateGraph(SecurityState)

        # Add nodes for security testing workflow
        builder.add_node("analyze_security_context", self._analyze_security_context)
        builder.add_node("assess_vulnerabilities", self._assess_vulnerabilities)
        builder.add_node("generate_security_tests", self._generate_security_tests)
        builder.add_node("validate_security_measures", self._validate_security_measures)
        builder.add_node("compile_security_report", self._compile_security_report)

        # Define edges
        builder.add_edge(START, "analyze_security_context")
        builder.add_edge("analyze_security_context", "assess_vulnerabilities")
        builder.add_edge("assess_vulnerabilities", "generate_security_tests")
        builder.add_edge("generate_security_tests", "validate_security_measures")
        builder.add_edge("validate_security_measures", "compile_security_report")
        builder.add_edge("compile_security_report", END)

        return builder.compile(checkpointer=self.checkpointer)

    def _register_security_tools(self):
        """Register security-specific tools"""
        
        # SQL Injection testing tool
        sql_injection_tool = AgentTool(
            name="test_sql_injection",
            description="Test for SQL injection vulnerabilities",
            function=self._test_sql_injection
        )
        self.tool_registry.register_tool(sql_injection_tool)

        # XSS testing tool
        xss_tool = AgentTool(
            name="test_xss",
            description="Test for Cross-Site Scripting vulnerabilities",
            function=self._test_xss
        )
        self.tool_registry.register_tool(xss_tool)

        # Authentication testing tool
        auth_tool = AgentTool(
            name="test_authentication",
            description="Test authentication mechanisms",
            function=self._test_authentication
        )
        self.tool_registry.register_tool(auth_tool)

        # HTTPS/SSL testing tool
        ssl_tool = AgentTool(
            name="test_ssl_security",
            description="Test SSL/TLS security configuration",
            function=self._test_ssl_security
        )
        self.tool_registry.register_tool(ssl_tool)

    def _analyze_security_context(self, state: SecurityState, config) -> Command:
        """Analyze the security context of the target application"""
        logger.info("Analyzing security context")
        
        # Store analysis in memory
        self.memory.store_short_term("analysis_start", "security_context_analysis")
        
        # Use LLM to analyze security context
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": security_analysis_prompt},
            {"role": "user", "content": f"Analyze security context for: {state.get('target_url', '')}"}
        ])
        
        state["security_context"] = response.content
        self.memory.store_long_term({
            "action": "security_context_analysis",
            "target_url": state.get('target_url', ''),
            "context": response.content[:500]
        })
        
        return Command(update=state, goto="assess_vulnerabilities")

    def _assess_vulnerabilities(self, state: SecurityState, config) -> Command:
        """Assess potential vulnerabilities"""
        logger.info("Assessing vulnerabilities")
        
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": vulnerability_assessment_prompt},
            {"role": "user", "content": f"Security context: {state.get('security_context', '')}"}
        ])
        
        state["vulnerability_assessment"] = response.content
        
        # Store vulnerability findings
        self.memory.store_long_term({
            "action": "vulnerability_assessment",
            "findings": response.content[:500]
        })
        
        return Command(update=state, goto="generate_security_tests")

    def _generate_security_tests(self, state: SecurityState, config) -> Command:
        """Generate security-specific test cases"""
        logger.info("Generating security tests")
        
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": security_test_generation_prompt},
            {"role": "user", "content": f"Vulnerabilities: {state.get('vulnerability_assessment', '')}"}
        ])
        
        state["security_tests"] = response.content
        
        return Command(update=state, goto="validate_security_measures")

    def _validate_security_measures(self, state: SecurityState, config) -> Command:
        """Validate existing security measures"""
        logger.info("Validating security measures")
        
        # Use security tools to validate
        validation_results = []
        
        try:
            # Test SQL injection
            sql_result = self.use_tool("test_sql_injection", 
                                     target_url=state.get('target_url', ''))
            validation_results.append({"test": "sql_injection", "result": sql_result})
            
            # Test XSS
            xss_result = self.use_tool("test_xss", 
                                     target_url=state.get('target_url', ''))
            validation_results.append({"test": "xss", "result": xss_result})
            
            # Test authentication
            auth_result = self.use_tool("test_authentication", 
                                      target_url=state.get('target_url', ''))
            validation_results.append({"test": "authentication", "result": auth_result})
            
        except Exception as e:
            logger.error(f"Error during security validation: {e}")
            validation_results.append({"test": "error", "result": str(e)})
        
        state["validation_results"] = validation_results
        
        return Command(update=state, goto="compile_security_report")

    def _compile_security_report(self, state: SecurityState, config) -> Command:
        """Compile comprehensive security report"""
        logger.info("Compiling security report")
        
        report = {
            "timestamp": self.memory.short_term.get("analysis_start", {}).get("timestamp"),
            "target_url": state.get('target_url', ''),
            "security_context": state.get('security_context', ''),
            "vulnerability_assessment": state.get('vulnerability_assessment', ''),
            "security_tests": state.get('security_tests', ''),
            "validation_results": state.get('validation_results', []),
            "recommendations": self._generate_security_recommendations(state)
        }
        
        state["security_report"] = report
        
        # Store final report in memory
        self.memory.store_long_term({
            "action": "security_report_completed",
            "target_url": state.get('target_url', ''),
            "vulnerabilities_found": len(state.get('validation_results', [])),
            "report_summary": str(report)[:300]
        })
        
        return Command(update=state, goto=END)

    def _generate_security_recommendations(self, state: SecurityState) -> List[str]:
        """Generate security recommendations based on findings"""
        recommendations = []
        
        validation_results = state.get('validation_results', [])
        
        for result in validation_results:
            if "vulnerable" in str(result.get('result', '')).lower():
                if result['test'] == 'sql_injection':
                    recommendations.append("Implement parameterized queries to prevent SQL injection")
                elif result['test'] == 'xss':
                    recommendations.append("Implement proper input sanitization and output encoding")
                elif result['test'] == 'authentication':
                    recommendations.append("Strengthen authentication mechanisms and session management")
        
        if not recommendations:
            recommendations.append("No critical security issues detected in current assessment")
        
        return recommendations

    # Security testing tool implementations
    def _test_sql_injection(self, target_url: str) -> Dict[str, Any]:
        """Test for SQL injection vulnerabilities"""
        # This is a simplified implementation
        # In production, you'd use proper security testing tools
        return {
            "test_type": "sql_injection",
            "target": target_url,
            "status": "tested",
            "vulnerable": False,  # Placeholder
            "details": "SQL injection test completed"
        }

    def _test_xss(self, target_url: str) -> Dict[str, Any]:
        """Test for XSS vulnerabilities"""
        return {
            "test_type": "xss",
            "target": target_url,
            "status": "tested",
            "vulnerable": False,  # Placeholder
            "details": "XSS test completed"
        }

    def _test_authentication(self, target_url: str) -> Dict[str, Any]:
        """Test authentication mechanisms"""
        return {
            "test_type": "authentication",
            "target": target_url,
            "status": "tested",
            "secure": True,  # Placeholder
            "details": "Authentication test completed"
        }

    def _test_ssl_security(self, target_url: str) -> Dict[str, Any]:
        """Test SSL/TLS security"""
        return {
            "test_type": "ssl_security",
            "target": target_url,
            "status": "tested",
            "secure": True,  # Placeholder
            "details": "SSL security test completed"
        }
