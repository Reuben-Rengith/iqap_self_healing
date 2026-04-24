"""Self-healing agent for automatic test recovery."""

import logging
import json
import time
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
import sys
from pathlib import Path

# Add src directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))

from app.agents.self_healing.state import SelfHealingState, ElementContext, HealingAttempt
from app.agents.self_healing.prompts import (
    SELF_HEALING_SYSTEM_PROMPT,
    ELEMENT_RECOVERY_PROMPT,
    SELECTOR_ANALYSIS_PROMPT,
    LEARNING_EXTRACTION_PROMPT
)

# Import LLM using new infrastructure (supports SSL configuration)
try:
    from iqap.infrastructure.ai import LLMProviderFactory
    from app.core.config import settings
    LLM_AVAILABLE = True
except ImportError:
    LLM_AVAILABLE = False

logger = logging.getLogger(__name__)


class SelfHealingAgent:
    """
    Self-Healing Agent for automatic test recovery.
    
    Capabilities:
    - Detect failed element locators
    - Generate alternative selectors using AI
    - Try multiple healing strategies
    - Learn from successful recoveries
    - Track healing effectiveness
    """
    
    def __init__(self, llm_config: Optional[Dict[str, Any]] = None):
        self.llm_config = llm_config or {}
        self.state = SelfHealingState()
        self.system_prompt = SELF_HEALING_SYSTEM_PROMPT
        self._llm = None
        
    @property
    def llm(self):
        """Lazy load LLM with SSL configuration support"""
        if self._llm is None and LLM_AVAILABLE:
            try:
                # Use new LLM infrastructure which properly handles SSL/proxy configuration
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
                
                self._llm = LLMProviderFactory.create_from_config(llm_config)
                logger.info(f"Initialized LLM for self-healing with SSL configuration (ssl_verify={llm_config['ssl_verify']})")
            except Exception as e:
                logger.warning(f"Failed to initialize LLM: {e}")
                self._llm = None
        return self._llm
    
    async def query_llm(self, user_message: str, response_format: Optional[Dict[str, Any]] = None) -> str:
        """Query the LLM with a message"""
        if not self.llm:
            logger.warning("LLM not available, returning empty response")
            return "[]"
        
        try:
            # Create combined prompt (system + user)
            combined_prompt = f"{self.system_prompt}\n\n{user_message}"
            
            # Use generate_completion method from new infrastructure
            response_content = await self.llm.generate_completion(combined_prompt)
            
            # Log first 500 chars of response for debugging
            logger.debug(f"LLM Response (first 500 chars): {response_content[:500] if response_content else 'EMPTY'}")
            
            return response_content
        except Exception as e:
            logger.error(f"Error querying LLM: {e}")
            return "[]"
    
    async def heal_selector(
        self,
        original_selector: str,
        action_type: str,
        failure_reason: str,
        page_context: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Main healing method - attempts to find working alternative selector.
        
        Args:
            original_selector: The selector that failed
            action_type: Type of action (click, type, etc.)
            failure_reason: Why the selector failed
            page_context: Context about the page (html, url, etc.)
            config: Healing configuration
            
        Returns:
            Dict with healing results
        """
        logger.info(f"Starting self-healing for selector: {original_selector}")
        
        # Initialize state
        self.state.start_healing()
        self.state.element_context = ElementContext(
            original_selector=original_selector,
            action_type=action_type,
            page_url=page_context.get("url", ""),
            page_title=page_context.get("title"),
            surrounding_html=page_context.get("html"),
            element_text=page_context.get("element_text"),
            element_type=page_context.get("element_type"),
            attributes=page_context.get("attributes", {}),
            position=page_context.get("position", {})
        )
        
        # Apply config
        if config:
            self._apply_config(config)
        
        # Step 1: Analyze failure and get AI suggestions
        ai_suggestions = await self._get_ai_suggestions(
            original_selector,
            action_type,
            failure_reason,
            page_context
        )
        self.state.ai_suggestions = ai_suggestions
        
        # Step 2: Load historical learnings
        historical_patterns = await self._load_historical_patterns(
            original_selector,
            action_type,
            page_context.get("url", "")
        )
        self.state.similar_past_healings = historical_patterns
        
        # Step 3: Generate all potential alternatives
        alternatives = self._generate_alternatives(
            original_selector,
            ai_suggestions,
            historical_patterns,
            page_context
        )
        
        # Step 4: Try alternatives in order of confidence
        successful_alternative = await self._try_alternatives(
            alternatives,
            page_context
        )
        
        # Step 5: Complete healing
        self.state.complete_healing(success=bool(successful_alternative))
        
        # Step 6: Extract learning if successful
        if successful_alternative:
            learning = await self._extract_learning(
                original_selector,
                successful_alternative,
                page_context
            )
            self.state.learned_patterns.append(learning)
        
        # Return results
        result = {
            "success": bool(successful_alternative),
            "original_selector": original_selector,
            "healed_selector": successful_alternative["selector"] if successful_alternative else None,
            "strategy": successful_alternative["strategy"] if successful_alternative else None,
            "confidence": successful_alternative["confidence"] if successful_alternative else 0,
            "attempts_made": self.state.current_attempt,
            "duration_ms": self.state.healing_duration_ms,
            "all_attempts": [
                {
                    "selector": a.selector,
                    "strategy": a.strategy,
                    "success": a.success,
                    "confidence": a.confidence_score,
                    "error": a.error_message
                }
                for a in self.state.attempts
            ],
            "ai_suggestions": ai_suggestions[:5],  # Top 5 AI suggestions
            "learning": self.state.learned_patterns[-1] if self.state.learned_patterns else None
        }
        
        logger.info(f"{'Healing succeeded' if result['success'] else 'Healing failed'}: {original_selector}")
        
        return result
    
    async def _get_ai_suggestions(
        self,
        original_selector: str,
        action_type: str,
        failure_reason: str,
        page_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Get AI-powered alternative selectors"""
        logger.info("Getting AI suggestions for healing...")
        
        # Build prompt with context
        prompt = ELEMENT_RECOVERY_PROMPT.format(
            original_selector=original_selector,
            action_type=action_type,
            failure_reason=failure_reason,
            page_url=page_context.get("url", ""),
            page_title=page_context.get("title", ""),
            element_info=json.dumps(page_context.get("attributes", {}), indent=2),
            page_html=self._sanitize_html(page_context.get("html", ""))[:3000],  # Limit HTML size
            historical_data=self._format_historical_context(page_context)
        )
        
        try:
            # Query LLM
            response = await self.query_llm(
                user_message=prompt,
                response_format={"type": "json_object"}
            )
            
            # Extract JSON from response (handle markdown code blocks)
            response_text = response.strip()
            
            # Check if response contains markdown code blocks (can be anywhere in the response)
            if "```" in response_text:
                # Find the actual JSON content between ```json and ```
                lines = response_text.split("\n")
                json_lines = []
                in_code_block = False
                for line in lines:
                    line_stripped = line.strip()
                    # Detect code block start/end
                    if line_stripped.startswith("```"):
                        in_code_block = not in_code_block
                        continue
                    # Collect lines that are inside code block
                    if in_code_block:
                        json_lines.append(line)
                
                if json_lines:
                    response_text = "\n".join(json_lines)
                else:
                    # If we didn't find anything in code blocks, try to find JSON array/object
                    # Look for [ or { to start of JSON
                    if "[" in response_text:
                        start_idx = response_text.find("[")
                        end_idx = response_text.rfind("]") + 1
                        response_text = response_text[start_idx:end_idx]
                    elif "{" in response_text:
                        start_idx = response_text.find("{")
                        end_idx = response_text.rfind("}") + 1
                        response_text = response_text[start_idx:end_idx]
            
            # Parse response
            if not response_text or response_text == "[]":
                logger.warning("LLM returned empty or no suggestions")
                return []
                
            suggestions = json.loads(response_text)
            if isinstance(suggestions, dict) and "alternatives" in suggestions:
                suggestions = suggestions["alternatives"]
            elif not isinstance(suggestions, list):
                suggestions = []
            
            # Sort by confidence
            suggestions.sort(key=lambda x: x.get("confidence", 0), reverse=True)
            
            logger.info(f"Got {len(suggestions)} AI suggestions")
            return suggestions
            
        except json.JSONDecodeError as e:
            logger.error(f"Error parsing JSON from LLM response: {e}")
            logger.debug(f"Raw LLM response: {response[:500] if 'response' in locals() else 'N/A'}")
            return []
        except Exception as e:
            logger.error(f"Error getting AI suggestions: {e}")
            return []
    
    def _generate_alternatives(
        self,
        original_selector: str,
        ai_suggestions: List[Dict[str, Any]],
        historical_patterns: List[Dict[str, Any]],
        page_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Generate all alternative selectors from multiple sources"""
        alternatives = []
        
        # Add AI suggestions (highest priority)
        for i, suggestion in enumerate(ai_suggestions):
            alternatives.append({
                "selector": suggestion.get("selector"),
                "strategy": suggestion.get("strategy", "ai"),
                "confidence": suggestion.get("confidence", 80),
                "source": "ai",
                "priority": i,
                "explanation": suggestion.get("explanation", "")
            })
        
        # Add historical pattern-based alternatives
        for i, pattern in enumerate(historical_patterns):
            healed_selector = pattern.get("healed_selector")
            if healed_selector and healed_selector not in [a["selector"] for a in alternatives]:
                alternatives.append({
                    "selector": healed_selector,
                    "strategy": pattern.get("strategy", "historical"),
                    "confidence": min(pattern.get("success_rate", 50) + 10, 95),
                    "source": "historical",
                    "priority": len(ai_suggestions) + i,
                    "explanation": f"Worked {pattern.get('success_count', 0)} times before"
                })
        
        # Add rule-based alternatives if enabled
        if self.state.strategies_enabled.get("xpath", True):
            xpath_alternatives = self._generate_xpath_alternatives(original_selector, page_context)
            alternatives.extend(xpath_alternatives)
        
        if self.state.strategies_enabled.get("text", True):
            text_alternatives = self._generate_text_based_alternatives(page_context)
            alternatives.extend(text_alternatives)
        
        if self.state.strategies_enabled.get("aria", True):
            aria_alternatives = self._generate_aria_alternatives(page_context)
            alternatives.extend(aria_alternatives)
        
        if self.state.strategies_enabled.get("attribute", True):
            attr_alternatives = self._generate_attribute_alternatives(page_context)
            alternatives.extend(attr_alternatives)
        
        # Remove duplicates and sort by confidence
        seen = set()
        unique_alternatives = []
        for alt in alternatives:
            if alt["selector"] and alt["selector"] not in seen:
                seen.add(alt["selector"])
                unique_alternatives.append(alt)
        
        unique_alternatives.sort(key=lambda x: x["confidence"], reverse=True)
        
        logger.info(f"Generated {len(unique_alternatives)} unique alternatives")
        return unique_alternatives
    
    async def _try_alternatives(
        self,
        alternatives: List[Dict[str, Any]],
        page_context: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Try alternative selectors until one works"""
        logger.info(f"Trying {len(alternatives)} alternative selectors...")
        
        for i, alternative in enumerate(alternatives):
            if not self.state.can_attempt_more():
                logger.warning("Max attempts reached")
                break
            
            selector = alternative["selector"]
            strategy = alternative["strategy"]
            confidence = alternative["confidence"]
            
            # Skip if below confidence threshold
            if confidence < self.state.min_confidence_score:
                logger.debug(f"Skipping {selector} (confidence {confidence} < {self.state.min_confidence_score})")
                continue
            
            logger.info(f"Attempt {i+1}/{len(alternatives)}: Trying {strategy} selector (confidence: {confidence})")
            
            start_time = time.time()
            
            action_type = self.state.element_context.action_type if self.state.element_context else ""
            success, error, element_attrs = await self._test_selector(
                selector,
                page_context,
                action_type=action_type
            )
            
            execution_time = int((time.time() - start_time) * 1000)
            
            # Record attempt
            attempt = HealingAttempt(
                selector=selector,
                strategy=strategy,
                success=success,
                confidence_score=confidence,
                error_message=error,
                execution_time_ms=execution_time,
                element_attributes=element_attrs
            )
            self.state.add_attempt(attempt)
            
            if success:
                logger.info(f"Found working selector: {selector}")
                return alternative
        
        logger.warning("No working alternative found")
        return None
    
    async def _test_selector(
        self,
        selector: str,
        page_context: Dict[str, Any],
        action_type: str = ""
    ) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """
        Test if a selector works by trying it on the actual page.
        Also validates that the element is appropriate for the action type.
        
        Returns:
            (success, error_message, element_attributes)
        """
        page_handler = page_context.get("page_handler")
        
        if not page_handler:
            logger.debug("No page handler available - cannot test selector")
            return False, "No page handler available", None
        
        try:
            if hasattr(page_handler, 'execute_action'):
                try:
                    result = await page_handler.execute_action(
                        action_name='get_text',
                        selector=selector,
                        timeout=2000
                    )
                    
                    if result.success:
                        # Element exists - now validate it's appropriate for the action
                        if action_type == 'type':
                            try:
                                el_info = await page_handler.execute_action(
                                    action_name='get_text',
                                    selector=selector,
                                    timeout=1000
                                )
                                # Use JS to check element type
                                page = page_context.get("page_handler")
                                if hasattr(page, 'page') and page.page:
                                    actual_page = page.page
                                    el_type_info = actual_page.evaluate(f"""(sel) => {{
                                        const el = document.querySelector(sel);
                                        if (!el) return null;
                                        return {{
                                            tagName: el.tagName.toLowerCase(),
                                            type: el.type || '',
                                            role: el.getAttribute('role') || ''
                                        }};
                                    }}""", selector)
                                    
                                    if el_type_info:
                                        tag = el_type_info.get('tagName', '')
                                        input_type = el_type_info.get('type', '')
                                        non_typeable = {'checkbox', 'radio', 'button', 'submit', 'hidden', 'file', 'image', 'reset', 'range', 'color'}
                                        
                                        if tag == 'input' and input_type in non_typeable:
                                            logger.debug(f"Selector {selector} rejected: <input type='{input_type}'> is not typeable")
                                            return False, f"Element is <input type='{input_type}'>, not a text field", None
                                        
                                        if tag in ('button', 'a', 'img', 'svg', 'label', 'span', 'div'):
                                            is_editable = el_type_info.get('role', '') in ('textbox', 'searchbox')
                                            if not is_editable:
                                                logger.debug(f"Selector {selector} rejected: <{tag}> is not a text input")
                                                return False, f"Element is <{tag}>, not a text field", None
                            except Exception as validation_err:
                                logger.debug(f"Element type validation skipped: {str(validation_err)[:80]}")
                        
                        logger.debug(f"Selector {selector} found and accessible")
                        return True, None, {}
                    else:
                        logger.debug(f"Selector {selector} not found: {result.message}")
                        return False, "Element not found", None
                        
                except Exception as e:
                    error_msg = str(e)
                    logger.debug(f"Error testing selector {selector}: {error_msg[:100]}")
                    return False, "Element not found", None
            else:
                logger.debug("Page handler doesn't have execute_action method")
                return False, "Cannot test selector - no execute_action method", None
                
        except Exception as e:
            logger.debug(f"Error testing selector {selector}: {str(e)[:100]}")
            return False, f"Error testing selector", None
    
    def _generate_xpath_alternatives(
        self,
        original_selector: str,
        page_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Generate XPath-based alternative selectors"""
        alternatives = []
        attrs = page_context.get("attributes", {})
        element_type = page_context.get("element_type", "")
        element_text = page_context.get("element_text", "")
        
        # Generate various XPath alternatives
        if element_type:
            # By ID
            if attrs.get("id"):
                alternatives.append({
                    "selector": f"//{element_type}[@id='{attrs['id']}']",
                    "strategy": "xpath",
                    "confidence": 90,
                    "source": "xpath_id",
                    "priority": 100
                })
            
            # By name
            if attrs.get("name"):
                alternatives.append({
                    "selector": f"//{element_type}[@name='{attrs['name']}']",
                    "strategy": "xpath",
                    "confidence": 85,
                    "source": "xpath_name",
                    "priority": 101
                })
            
            # By class
            if attrs.get("class"):
                class_name = attrs["class"].split()[0]  # Use first class
                alternatives.append({
                    "selector": f"//{element_type}[contains(@class, '{class_name}')]",
                    "strategy": "xpath",
                    "confidence": 65,
                    "source": "xpath_class",
                    "priority": 102
                })
            
            # By text
            if element_text:
                alternatives.append({
                    "selector": f"//{element_type}[text()='{element_text}']",
                    "strategy": "xpath",
                    "confidence": 75,
                    "source": "xpath_text",
                    "priority": 103
                })
        
        return alternatives
    
    def _generate_text_based_alternatives(
        self,
        page_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Generate text-based selectors"""
        alternatives = []
        element_text = page_context.get("element_text", "")
        
        if element_text:
            # Exact text match
            alternatives.append({
                "selector": f"text={element_text}",
                "strategy": "text",
                "confidence": 70,
                "source": "text_exact",
                "priority": 200
            })
            
            # Partial text match
            if len(element_text) > 10:
                partial = element_text[:min(20, len(element_text))]
                alternatives.append({
                    "selector": f"text={partial}",
                    "strategy": "text",
                    "confidence": 60,
                    "source": "text_partial",
                    "priority": 201
                })
        
        return alternatives
    
    def _generate_aria_alternatives(
        self,
        page_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Generate ARIA-based selectors"""
        alternatives = []
        attrs = page_context.get("attributes", {})
        
        # aria-label
        if attrs.get("aria-label"):
            alternatives.append({
                "selector": f"[aria-label='{attrs['aria-label']}']",
                "strategy": "aria",
                "confidence": 85,
                "source": "aria_label",
                "priority": 300
            })
        
        # role
        if attrs.get("role"):
            alternatives.append({
                "selector": f"[role='{attrs['role']}']",
                "strategy": "aria",
                "confidence": 70,
                "source": "aria_role",
                "priority": 301
            })
        
        # aria-labelledby
        if attrs.get("aria-labelledby"):
            alternatives.append({
                "selector": f"[aria-labelledby='{attrs['aria-labelledby']}']",
                "strategy": "aria",
                "confidence": 80,
                "source": "aria_labelledby",
                "priority": 302
            })
        
        return alternatives
    
    def _generate_attribute_alternatives(
        self,
        page_context: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Generate attribute-based selectors"""
        alternatives = []
        attrs = page_context.get("attributes", {})
        
        # data-testid (highest priority)
        if attrs.get("data-testid"):
            alternatives.append({
                "selector": f"[data-testid='{attrs['data-testid']}']",
                "strategy": "attribute",
                "confidence": 95,
                "source": "data_testid",
                "priority": 400
            })
        
        # data-* attributes
        for key, value in attrs.items():
            if key.startswith("data-") and key != "data-testid":
                alternatives.append({
                    "selector": f"[{key}='{value}']",
                    "strategy": "attribute",
                    "confidence": 85,
                    "source": f"data_attr_{key}",
                    "priority": 401
                })
        
        # type attribute (for inputs)
        if attrs.get("type"):
            alternatives.append({
                "selector": f"[type='{attrs['type']}']",
                "strategy": "attribute",
                "confidence": 60,
                "source": "type_attr",
                "priority": 402
            })
        
        # placeholder
        if attrs.get("placeholder"):
            alternatives.append({
                "selector": f"[placeholder='{attrs['placeholder']}']",
                "strategy": "attribute",
                "confidence": 75,
                "source": "placeholder_attr",
                "priority": 403
            })
        
        return alternatives
    
    async def _load_historical_patterns(
        self,
        original_selector: str,
        action_type: str,
        page_url: str
    ) -> List[Dict[str, Any]]:
        """Load historical healing patterns (would query database)"""
        # Placeholder - would query SelfHealingLearning table
        # For now, return empty list
        return []
    
    async def _extract_learning(
        self,
        original_selector: str,
        successful_alternative: Dict[str, Any],
        page_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract learning pattern from successful healing"""
        logger.info("Extracting learning from successful healing...")
        
        prompt = LEARNING_EXTRACTION_PROMPT.format(
            original_selector=original_selector,
            healed_selector=successful_alternative["selector"],
            strategy=successful_alternative["strategy"],
            context=json.dumps({
                "url": page_context.get("url"),
                "element_type": page_context.get("element_type"),
                "action": self.state.element_context.action_type if self.state.element_context else ""
            })
        )
        
        try:
            response = await self.query_llm(
                user_message=prompt,
                response_format={"type": "json_object"}
            )
            learning = json.loads(response)
            logger.info(f"Extracted learning pattern: {learning.get('pattern_name', 'Unknown')}")
            return learning
        except Exception as e:
            logger.error(f"Error extracting learning: {e}")
            return {}
    
    def _apply_config(self, config: Dict[str, Any]) -> None:
        """Apply configuration to state"""
        if "max_attempts" in config:
            self.state.max_attempts = config["max_attempts"]
        if "min_confidence_score" in config:
            self.state.min_confidence_score = config["min_confidence_score"]
        if "auto_update" in config:
            self.state.auto_update = config["auto_update"]
        if "require_approval" in config:
            self.state.require_approval = config["require_approval"]
        if "strategies_enabled" in config:
            self.state.strategies_enabled.update(config["strategies_enabled"])
    
    def _sanitize_html(self, html: str) -> str:
        """Sanitize HTML for LLM consumption"""
        # Remove script and style tags
        import re
        html = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL | re.IGNORECASE)
        # Remove comments
        html = re.sub(r'<!--.*?-->', '', html, flags=re.DOTALL)
        # Collapse whitespace
        html = re.sub(r'\s+', ' ', html)
        return html.strip()
    
    def _format_historical_context(self, page_context: Dict[str, Any]) -> str:
        """Format historical healing data for prompt"""
        if not self.state.similar_past_healings:
            return "No historical healing data available for this context."
        
        lines = ["Similar past healings:"]
        for i, healing in enumerate(self.state.similar_past_healings[:3], 1):
            lines.append(f"{i}. {healing.get('original_selector')} → {healing.get('healed_selector')}")
            lines.append(f"   Strategy: {healing.get('strategy')}, Success rate: {healing.get('success_rate', 0)}%")
        
        return "\n".join(lines)

