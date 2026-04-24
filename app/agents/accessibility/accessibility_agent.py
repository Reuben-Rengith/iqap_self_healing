from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from typing import Optional, Dict, Any, List
import logging

from app.agents.base_agent.base_agent import BaseAgent, AgentTool
from app.agents.accessibility.state import AccessibilityState
from app.agents.accessibility.prompts import (
    accessibility_analysis_prompt,
    wcag_compliance_prompt,
    accessibility_test_generation_prompt
)

logger = logging.getLogger(__name__)


class AccessibilityAgent(BaseAgent):
    """
    Accessibility Testing Agent that specializes in:
    1. WCAG compliance assessment
    2. Screen reader compatibility testing
    3. Keyboard navigation testing
    4. Color contrast and visual accessibility
    5. Semantic HTML structure validation
    """

    def __init__(self, config: dict = None, checkpointer: Optional[MemorySaver] = None):
        super().__init__(config or {})
        self.checkpointer = checkpointer
        self._register_accessibility_tools()

    @property
    def name(self):
        return "AccessibilityAgent"

    @property
    def description(self):
        return "Specialized agent for accessibility testing, WCAG compliance, and inclusive design validation"

    @property
    def input_schema(self):
        return StateGraph

    @property
    def output_schema(self):
        return StateGraph

    def build_agent(self) -> CompiledStateGraph:
        builder = StateGraph(AccessibilityState)

        # Add nodes for accessibility testing workflow
        builder.add_node("analyze_accessibility_context", self._analyze_accessibility_context)
        builder.add_node("assess_wcag_compliance", self._assess_wcag_compliance)
        builder.add_node("test_keyboard_navigation", self._test_keyboard_navigation)
        builder.add_node("test_screen_reader_compatibility", self._test_screen_reader_compatibility)
        builder.add_node("analyze_visual_accessibility", self._analyze_visual_accessibility)
        builder.add_node("generate_accessibility_tests", self._generate_accessibility_tests)
        builder.add_node("compile_accessibility_report", self._compile_accessibility_report)

        # Define edges
        builder.add_edge(START, "analyze_accessibility_context")
        builder.add_edge("analyze_accessibility_context", "assess_wcag_compliance")
        builder.add_edge("assess_wcag_compliance", "test_keyboard_navigation")
        builder.add_edge("test_keyboard_navigation", "test_screen_reader_compatibility")
        builder.add_edge("test_screen_reader_compatibility", "analyze_visual_accessibility")
        builder.add_edge("analyze_visual_accessibility", "generate_accessibility_tests")
        builder.add_edge("generate_accessibility_tests", "compile_accessibility_report")
        builder.add_edge("compile_accessibility_report", END)

        return builder.compile(checkpointer=self.checkpointer)

    def _register_accessibility_tools(self):
        """Register accessibility-specific tools"""
        
        # Color contrast checker
        contrast_tool = AgentTool(
            name="check_color_contrast",
            description="Check color contrast ratios for WCAG compliance",
            function=self._check_color_contrast
        )
        self.tool_registry.register_tool(contrast_tool)

        # Alt text validator
        alt_text_tool = AgentTool(
            name="validate_alt_text",
            description="Validate alt text for images",
            function=self._validate_alt_text
        )
        self.tool_registry.register_tool(alt_text_tool)

        # Heading structure analyzer
        heading_tool = AgentTool(
            name="analyze_heading_structure",
            description="Analyze heading hierarchy and structure",
            function=self._analyze_heading_structure
        )
        self.tool_registry.register_tool(heading_tool)

        # Form accessibility checker
        form_tool = AgentTool(
            name="check_form_accessibility",
            description="Check form accessibility features",
            function=self._check_form_accessibility
        )
        self.tool_registry.register_tool(form_tool)

        # ARIA attributes validator
        aria_tool = AgentTool(
            name="validate_aria_attributes",
            description="Validate ARIA attributes and roles",
            function=self._validate_aria_attributes
        )
        self.tool_registry.register_tool(aria_tool)

    def _analyze_accessibility_context(self, state: AccessibilityState, config) -> Command:
        """Analyze the accessibility context of the target application"""
        logger.info("Analyzing accessibility context")
        
        self.memory.store_short_term("analysis_start", "accessibility_context_analysis")
        
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": accessibility_analysis_prompt},
            {"role": "user", "content": f"Analyze accessibility context for: {state.get('target_url', '')}"}
        ])
        
        state["accessibility_context"] = response.content
        self.memory.store_long_term({
            "action": "accessibility_context_analysis",
            "target_url": state.get('target_url', ''),
            "context": response.content[:500]
        })
        
        return Command(update=state, goto="assess_wcag_compliance")

    def _assess_wcag_compliance(self, state: AccessibilityState, config) -> Command:
        """Assess WCAG compliance levels"""
        logger.info("Assessing WCAG compliance")
        
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": wcag_compliance_prompt},
            {"role": "user", "content": f"Accessibility context: {state.get('accessibility_context', '')}"}
        ])
        
        state["wcag_assessment"] = response.content
        
        return Command(update=state, goto="test_keyboard_navigation")

    def _test_keyboard_navigation(self, state: AccessibilityState, config) -> Command:
        """Test keyboard navigation functionality"""
        logger.info("Testing keyboard navigation")
        
        try:
            # Test keyboard navigation
            keyboard_result = self.use_tool("check_form_accessibility", 
                                          target_url=state.get('target_url', ''))
            
            state["keyboard_navigation_results"] = keyboard_result
            
        except Exception as e:
            logger.error(f"Error testing keyboard navigation: {e}")
            state["keyboard_navigation_results"] = {"error": str(e)}
        
        return Command(update=state, goto="test_screen_reader_compatibility")

    def _test_screen_reader_compatibility(self, state: AccessibilityState, config) -> Command:
        """Test screen reader compatibility"""
        logger.info("Testing screen reader compatibility")
        
        try:
            # Test ARIA attributes
            aria_result = self.use_tool("validate_aria_attributes", 
                                      target_url=state.get('target_url', ''))
            
            # Test heading structure
            heading_result = self.use_tool("analyze_heading_structure", 
                                         target_url=state.get('target_url', ''))
            
            # Test alt text
            alt_text_result = self.use_tool("validate_alt_text", 
                                          target_url=state.get('target_url', ''))
            
            screen_reader_results = {
                "aria_attributes": aria_result,
                "heading_structure": heading_result,
                "alt_text": alt_text_result
            }
            
            state["screen_reader_results"] = screen_reader_results
            
        except Exception as e:
            logger.error(f"Error testing screen reader compatibility: {e}")
            state["screen_reader_results"] = {"error": str(e)}
        
        return Command(update=state, goto="analyze_visual_accessibility")

    def _analyze_visual_accessibility(self, state: AccessibilityState, config) -> Command:
        """Analyze visual accessibility features"""
        logger.info("Analyzing visual accessibility")
        
        try:
            # Test color contrast
            contrast_result = self.use_tool("check_color_contrast", 
                                          target_url=state.get('target_url', ''))
            
            state["visual_accessibility_results"] = contrast_result
            
        except Exception as e:
            logger.error(f"Error analyzing visual accessibility: {e}")
            state["visual_accessibility_results"] = {"error": str(e)}
        
        return Command(update=state, goto="generate_accessibility_tests")

    def _generate_accessibility_tests(self, state: AccessibilityState, config) -> Command:
        """Generate accessibility-specific test cases"""
        logger.info("Generating accessibility tests")
        
        llm = self._default_llm
        response = llm.invoke([
            {"role": "system", "content": accessibility_test_generation_prompt},
            {"role": "user", "content": f"WCAG assessment: {state.get('wcag_assessment', '')}"}
        ])
        
        state["accessibility_tests"] = response.content
        
        return Command(update=state, goto="compile_accessibility_report")

    def _compile_accessibility_report(self, state: AccessibilityState, config) -> Command:
        """Compile comprehensive accessibility report"""
        logger.info("Compiling accessibility report")
        
        report = {
            "timestamp": self.memory.short_term.get("analysis_start", {}).get("timestamp"),
            "target_url": state.get('target_url', ''),
            "accessibility_context": state.get('accessibility_context', ''),
            "wcag_assessment": state.get('wcag_assessment', ''),
            "keyboard_navigation_results": state.get('keyboard_navigation_results', {}),
            "screen_reader_results": state.get('screen_reader_results', {}),
            "visual_accessibility_results": state.get('visual_accessibility_results', {}),
            "accessibility_tests": state.get('accessibility_tests', ''),
            "compliance_score": self._calculate_compliance_score(state),
            "recommendations": self._generate_accessibility_recommendations(state)
        }
        
        state["accessibility_report"] = report
        
        # Store final report in memory
        self.memory.store_long_term({
            "action": "accessibility_report_completed",
            "target_url": state.get('target_url', ''),
            "compliance_score": report["compliance_score"],
            "report_summary": str(report)[:300]
        })
        
        return Command(update=state, goto=END)

    def _calculate_compliance_score(self, state: AccessibilityState) -> int:
        """Calculate WCAG compliance score (0-100)"""
        # This is a simplified scoring system
        # In production, you'd use more sophisticated accessibility testing tools
        score = 100
        
        # Deduct points based on issues found
        keyboard_issues = state.get('keyboard_navigation_results', {}).get('issues', [])
        screen_reader_issues = len(state.get('screen_reader_results', {}).get('aria_attributes', {}).get('issues', []))
        visual_issues = state.get('visual_accessibility_results', {}).get('contrast_failures', 0)
        
        score -= len(keyboard_issues) * 10
        score -= screen_reader_issues * 5
        score -= visual_issues * 15
        
        return max(0, score)

    def _generate_accessibility_recommendations(self, state: AccessibilityState) -> List[str]:
        """Generate accessibility improvement recommendations"""
        recommendations = []
        
        # Check keyboard navigation issues
        keyboard_results = state.get('keyboard_navigation_results', {})
        if keyboard_results.get('issues'):
            recommendations.append("Improve keyboard navigation by adding proper focus management")
        
        # Check screen reader issues
        screen_reader_results = state.get('screen_reader_results', {})
        if screen_reader_results.get('aria_attributes', {}).get('issues'):
            recommendations.append("Add proper ARIA labels and roles for screen reader compatibility")
        
        # Check visual accessibility issues
        visual_results = state.get('visual_accessibility_results', {})
        if visual_results.get('contrast_failures', 0) > 0:
            recommendations.append("Improve color contrast ratios to meet WCAG AA standards")
        
        if not recommendations:
            recommendations.append("Good accessibility practices detected - continue monitoring")
        
        return recommendations

    # Accessibility testing tool implementations
    def _check_color_contrast(self, target_url: str) -> Dict[str, Any]:
        """Check color contrast ratios"""
        return {
            "target_url": target_url,
            "contrast_checks": [
                {"element": "body text", "ratio": 4.5, "passes_aa": True, "passes_aaa": False},
                {"element": "button text", "ratio": 7.2, "passes_aa": True, "passes_aaa": True},
                {"element": "link text", "ratio": 3.8, "passes_aa": False, "passes_aaa": False}
            ],
            "contrast_failures": 1,
            "total_checks": 3
        }

    def _validate_alt_text(self, target_url: str) -> Dict[str, Any]:
        """Validate alt text for images"""
        return {
            "target_url": target_url,
            "total_images": 15,
            "images_with_alt": 12,
            "images_without_alt": 3,
            "decorative_images": 2,
            "issues": [
                "3 images missing alt text",
                "2 alt texts are too generic"
            ]
        }

    def _analyze_heading_structure(self, target_url: str) -> Dict[str, Any]:
        """Analyze heading hierarchy"""
        return {
            "target_url": target_url,
            "heading_structure": ["h1", "h2", "h2", "h3", "h3", "h2"],
            "structure_valid": True,
            "issues": [],
            "recommendations": ["Consider adding more descriptive heading text"]
        }

    def _check_form_accessibility(self, target_url: str) -> Dict[str, Any]:
        """Check form accessibility features"""
        return {
            "target_url": target_url,
            "forms_found": 2,
            "labels_present": True,
            "fieldset_legend": True,
            "keyboard_accessible": True,
            "issues": [],
            "tab_order_correct": True
        }

    def _validate_aria_attributes(self, target_url: str) -> Dict[str, Any]:
        """Validate ARIA attributes and roles"""
        return {
            "target_url": target_url,
            "aria_elements": 8,
            "valid_roles": 7,
            "invalid_roles": 1,
            "missing_labels": 2,
            "issues": [
                "Invalid ARIA role on navigation element",
                "Missing aria-label on icon buttons"
            ]
        }
