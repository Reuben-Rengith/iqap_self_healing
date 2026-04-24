from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from typing import Optional
import logging
import json

from app.agents.base_agent.base_agent import BaseAgent
from app.agents.dom_analysis.state import DomAnalysisState
from app.agents.dom_analysis.prompts import parse_dom, feedback_prompt
from app.schemas.schemas import LLMResponse

logger = logging.getLogger(__name__)


class DomAnalysisAgent(BaseAgent):
    """
    DOM Analysis Agent routes queries through the following flow:
    1. Receive queries from Coordinator
    2. Parse DOM structure
    3. Extract relevant elements
    4. Generate Playwright test cases
    5. Get feedback on test coverage
    6. Refine test cases if needed
    7. Send to Validation Agent
    """

    def __init__(self, config: dict = None, checkpointer: Optional[MemorySaver] = None):
        super().__init__(config)
        self.config = config or {}
        self.checkpointer = checkpointer

    @property
    def name(self):
        return "DomAnalysisAgent"

    @property
    def input_schema(self):
        return StateGraph

    @property
    def output_schema(self):
        return StateGraph

    @property
    def description(self):
        return "Receives queries, parses DOM, extracts elements, generates Playwright tests, gets feedback, refines, and sends to validation."

    def build_agent(self) -> CompiledStateGraph:
        builder = StateGraph(DomAnalysisState)

        # Add nodes - destinations parameter is declarative (what CAN happen)
        builder.add_node("parse_dom", self._parse_dom)
        builder.add_node("feedback_check", self._feedback_check)
        builder.add_node("send_to_validation", self._send_to_validation)

        # Add only unconditional edges
        # Conditional routing is handled by Command(goto=...) returns in node functions
        builder.add_edge(START, "parse_dom")
        # Note: parse_dom -> feedback_check routing handled by Command in _parse_dom
        # Note: feedback_check -> parse_dom/send_to_validation routing handled by Command in _feedback_check
        # Note: send_to_validation -> END routing handled by Command in _send_to_validation

        return builder.compile(checkpointer=self.checkpointer)

    def _parse_dom(self, state: DomAnalysisState, config) -> Command:
        # Parse DOM structure
        dom_prompt = parse_dom.format(
            AVAILABLE_PAGE_ELEMENTS=state.get("page_elements", "")
        )
        if state.get("suggested_improvements"):
            dom_prompt += f"\n\nSuggested improvements:\n{state['suggested_improvements']}\nIncorporate these into the test cases."
        
        # Try structured output first, but with better error handling
        try:
            # Check if the LLM supports structured output
            if hasattr(self._default_llm, 'with_structured_output'):
                llm = self._default_llm.with_structured_output(LLMResponse)
                response = llm.invoke(
                    input=[
                        {"role": "system", "content": dom_prompt},
                        {"role": "user", "content": state.get("user_query", "")},
                    ]
                )
                # Convert Pydantic model to plain dict - ensure all nested models are converted
                response_dict = response.model_dump(mode='python')
                
                # Double-check that steps are plain dicts (not Pydantic models)
                if 'steps' in response_dict and isinstance(response_dict['steps'], list):
                    response_dict['steps'] = [
                        step.model_dump(mode='python') if hasattr(step, 'model_dump') else step
                        for step in response_dict['steps']
                    ]
                
                state["generated_tests"] = response_dict
                logger.info(f"Successfully used structured output, generated {len(state['generated_tests'].get('steps', []))} steps")
            else:
                raise Exception("LLM does not support structured output")
                
        except Exception as e:
            logger.warning(f"Structured output failed, falling back to manual parsing: {e}")
            
            # Enhanced JSON prompt with better instructions
            json_prompt = dom_prompt + """

CRITICAL: You MUST return ONLY valid JSON. No explanations, no markdown, no code blocks.

Return this EXACT JSON structure:
{
  "steps": [
    {
      "action": "goto",
      "url": "https://www.saucedemo.com/",
      "description": "Navigate to the login page"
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
      "description": "Verify successful login"
    }
  ],
  "reasoning": "Test steps for login form validation"
}

IMPORTANT: 
- Use REAL selectors from the page elements provided
- Only return the JSON object, nothing else
- Ensure all JSON is properly formatted"""
            
            try:
                response = self._default_llm.invoke(
                    input=[
                        {"role": "system", "content": json_prompt},
                        {"role": "user", "content": state.get("user_query", "")},
                    ]
                )
                
                # Enhanced JSON parsing with multiple cleanup attempts
                json_str = response.content.strip()
                
                # Remove markdown code blocks
                if json_str.startswith("```json"):
                    json_str = json_str[7:]
                elif json_str.startswith("```"):
                    json_str = json_str[3:]
                if json_str.endswith("```"):
                    json_str = json_str[:-3]
                
                # Remove any leading/trailing whitespace
                json_str = json_str.strip()
                
                # Try to find JSON object boundaries
                start_idx = json_str.find('{')
                end_idx = json_str.rfind('}')
                if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                    json_str = json_str[start_idx:end_idx+1]
                
                logger.info(f"Attempting to parse JSON: {json_str[:200]}...")
                
                parsed_response = json.loads(json_str)
                
                # Validate the response structure
                if not isinstance(parsed_response, dict):
                    raise ValueError("Response is not a dictionary")
                
                if "steps" not in parsed_response:
                    parsed_response["steps"] = []
                
                if "reasoning" not in parsed_response:
                    parsed_response["reasoning"] = "Generated test steps"
                
                state["generated_tests"] = parsed_response
                logger.info(f"Successfully parsed JSON with {len(parsed_response.get('steps', []))} steps")
                
            except (json.JSONDecodeError, ValueError) as json_err:
                logger.error(f"Failed to parse JSON response: {json_err}")
                logger.error(f"Raw response: {response.content[:500] if 'response' in locals() else 'No response'}")
                
                # Create a comprehensive fallback response for login form testing
                fallback_steps = [
                    {
                        "action": "goto",
                        "url": "https://www.saucedemo.com/",
                        "description": "Navigate to the login page"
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
                
                state["generated_tests"] = {
                    "steps": fallback_steps,
                    "reasoning": f"Fallback test steps generated due to JSON parsing error: {str(json_err)}"
                }
                logger.info(f"Generated {len(fallback_steps)} fallback test steps")
        
        return Command(update=state, goto="feedback_check")

    def _feedback_check(self, state: DomAnalysisState, config) -> Command:
        # Initialize iteration counter if not present
        if "feedback_iterations" not in state:
            state["feedback_iterations"] = 0
        
        # Increment counter
        state["feedback_iterations"] += 1
        current_iteration = state["feedback_iterations"]
        
        logger.info(f"Feedback check iteration {current_iteration}")
        
        # Limit feedback iterations to prevent infinite loops
        MAX_ITERATIONS = 2
        if current_iteration >= MAX_ITERATIONS:
            logger.warning(f"Maximum feedback iterations ({MAX_ITERATIONS}) reached, proceeding to validation")
            return Command(update=state, goto="send_to_validation")
        
        # Get feedback on test coverage
        try:
            llm = self._default_llm
            logger.info(f"Requesting feedback from LLM (iteration {current_iteration})")
            response = llm.invoke(
                input=[
                    {
                        "role": "system",
                        "content": feedback_prompt.format(
                            generated_tests=state.get("generated_tests", "")
                        ),
                    },
                    {"role": "user", "content": state.get("user_query", "")},
                ]
            )
            
            response_text = response.content.strip().upper()
            logger.info(f"LLM feedback response: {response_text[:100]}")
            
            if "TESTS_ARE_SUFFICIENT" in response_text or "SUFFICIENT" in response_text:
                logger.info("LLM confirmed tests are sufficient, proceeding to validation")
                return Command(update=state, goto="send_to_validation")
            else:
                logger.info(f"LLM suggested improvements, triggering refinement iteration {current_iteration + 1}")
                state["suggested_improvements"] = str(response.content)
                return Command(update=state, goto="parse_dom")
        except Exception as e:
            logger.error(f"Error in feedback check: {e}")
            logger.info("Proceeding to validation due to error")
            return Command(update=state, goto="send_to_validation")

    def _send_to_validation(self, state: DomAnalysisState, config) -> Command:
        # Send to Validation Agent - return final state with generated tests
        logger.info(f"Validation complete. Returning {len(state.get('generated_tests', {}).get('steps', []))} test steps")
        return Command(update=state, goto=END)
