"""
Test Execution Service

Main orchestrator for test execution.
Refactored from the 2,119-line test_executor.py monolith.

This module has been modularized:
- test_execution_validators.py: Helper functions for validation
- test_execution_service.py: Main TestExecutionService class (this file)

All imports from this file continue to work as before.
"""
import asyncio
import logging
import re
from typing import List, Dict, Any, Optional
import re
from datetime import datetime, UTC

from src.iqap.infrastructure.automation.playwright import PlaywrightDriver
from src.iqap.infrastructure.ai import LLMProviderFactory

# Import for database updates (if db is passed)
try:
    from app.models.models import TestStep as DBTestStep
except ImportError:
    DBTestStep = None  # Will be None if models not available

# Import validation helpers from the modular file
from .test_execution_validators import (
    is_healable_error,
    is_form_submit_action,
    validate_form_submission,
    is_toggle_expand_click,
    validate_toggle_click,
)


logger = logging.getLogger(__name__)


class TestExecutionService:
    """
    Test Execution Service - Clean orchestrator.
    
    Responsibilities:
    - Generate test steps from natural language
    - Execute tests (Playwright or Selenium)
    - Coordinate visual regression testing
    - Manage test lifecycle
    
    Example:
        service = TestExecutionService(
            llm_config={"provider": "groq", "api_key": "..."}
        )
        
        # Generate steps
        steps = await service.generate_test_steps(
            prompt="Click login and enter credentials",
            target_url="https://example.com"
        )
        
        # Execute test
        result = await service.execute_test(
            test_run_id=123,
            steps=steps,
            framework="playwright"
        )
    """
    
    def __init__(
        self,
        llm_config: Dict[str, Any],
        websocket_manager: Any = None
    ):
        """
        Initialize service.
        
        Args:
            llm_config: LLM provider configuration
            websocket_manager: Optional WebSocket manager for real-time updates
        """
        self.llm_provider = LLMProviderFactory.create_from_config(llm_config)
        self.websocket_manager = websocket_manager
        self.active_executions: Dict[int, bool] = {}
        
        logger.info("Test Execution Service initialized")
    
    async def _should_stop_on_failure(self, test_run_id: int, db: Any) -> bool:
        """
        Determine if test execution should stop on failure.
        
        Uses inheritance hierarchy:
        1. TestRun.stop_on_failure (if set)
        2. TestSuite.stop_on_failure (if test run is linked to a suite and suite has it set)
        3. GlobalConfig.stop_on_failure (fallback default)
        
        Args:
            test_run_id: ID of the test run
            db: Database session
            
        Returns:
            True if execution should stop on failure, False otherwise
        """
        if not db:
            # No database - default to True (stop on failure)
            return True
        
        try:
            from app.models.models import TestRun as DBTestRun, TestSuite as DBTestSuite, GlobalConfig
            
            # Get test run
            test_run = db.query(DBTestRun).filter(DBTestRun.id == test_run_id).first()
            if not test_run:
                return True  # Default to stop
            
            # Level 1: Check TestRun setting
            if test_run.stop_on_failure is not None:
                logger.debug(f"Using TestRun stop_on_failure setting: {test_run.stop_on_failure}")
                return test_run.stop_on_failure
            
            # Level 2: Check TestSuite setting (if linked)
            if test_run.test_suites:
                suite = test_run.test_suites[0]  # Get first linked suite
                if suite.stop_on_failure is not None:
                    logger.debug(f"Using TestSuite '{suite.name}' stop_on_failure setting: {suite.stop_on_failure}")
                    return suite.stop_on_failure
            
            # Level 3: Check GlobalConfig setting
            global_config = db.query(GlobalConfig).filter(GlobalConfig.id == 1).first()
            if global_config:
                logger.debug(f"Using GlobalConfig stop_on_failure setting: {global_config.stop_on_failure}")
                return global_config.stop_on_failure
            
            # Ultimate fallback: Default to True (stop on failure)
            logger.debug("No stop_on_failure config found, defaulting to True")
            return True
            
        except Exception as e:
            logger.warning(f"Error checking stop_on_failure config: {e}, defaulting to True")
            return True
    
    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None,
        framework: str = "playwright"
    ) -> List[Dict[str, Any]]:
        """
        Generate test steps from natural language prompt (BATCH mode - all at once).

        Args:
            prompt: Natural language test description
            target_url: URL to test
            page_elements: Optional DOM elements from page
            framework: "playwright" or "selenium"

        Returns:
            List of test step dicts
        """
        try:
            logger.info(f"Generating test steps for: {target_url}")

            # Generate steps using LLM
            response = await self.llm_provider.generate_test_steps(
                prompt=prompt,
                target_url=target_url,
                page_elements=page_elements
            )

            logger.info(f"Generated {len(response.steps)} steps")

            return response.steps

        except Exception as e:
            logger.error(f"Step generation failed: {e}")
            raise

    async def generate_next_step(
        self,
        remaining_instructions: str,
        completed_steps: List[Dict[str, Any]],
        page_elements: Dict[str, Any],
        current_url: str = "",
        current_instruction_index: int = None,
        instruction_list: List[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Generate the NEXT SINGLE step using progressive generation.
        
        This method re-scrapes the DOM before each step, solving the multi-step
        login problem where elements (like password fields) only appear after
        clicking "Continue".
        
        NEW: Index-based tracking for reliable execution of repeated instructions.
        When instruction_list and current_instruction_index are provided, we use
        precise index-based tracking instead of description matching.
        
        Args:
            remaining_instructions: User instructions not yet completed (legacy)
            completed_steps: Steps already generated and executed
            page_elements: Current DOM elements (freshly scraped)
            current_url: Current page URL
            current_instruction_index: Index of current instruction to execute (0-based)
            instruction_list: Pre-parsed list of all instructions
            
        Returns:
            Single step dict, or None if all instructions completed
        """
        try:
            # Log progress based on tracking mode
            if instruction_list is not None and current_instruction_index is not None:
                logger.info(f"Progressive generation: instruction {current_instruction_index + 1}/{len(instruction_list)}")
                if current_instruction_index < len(instruction_list):
                    logger.info(f"   Current: {instruction_list[current_instruction_index][:80]}...")
            else:
                logger.info(f"Progressive generation: generating next step...")
                logger.info(f"   Remaining instructions: {remaining_instructions[:100]}...")
            logger.info(f"   Completed steps: {len(completed_steps)}")
            
            # Use the LLM to generate the next single step
            step = await self.llm_provider.generate_single_step(
                remaining_instructions=remaining_instructions,
                completed_steps=completed_steps,
                page_elements=page_elements,
                current_url=current_url,
                current_instruction_index=current_instruction_index,
                instruction_list=instruction_list
            )
            
            if step and step.get("action") != "DONE":
                logger.info(f"Next step: {step.get('action')} - {step.get('description', '')[:50]}")
                return step
            else:
                logger.info(f"All instructions completed!")
                return None
                
        except Exception as e:
            logger.error(f"Progressive step generation failed: {e}")
            raise

    async def execute_test(
        self,
        test_run_id: int,
        steps: List[Dict[str, Any]],
        framework: str = "playwright",
        browser_type: str = "chromium",
        headless: bool = True,
        db: Any = None
    ) -> Dict[str, Any]:
        """
        Execute test steps.
        
        Args:
            test_run_id: Test run ID
            steps: List of test steps to execute
            framework: "playwright" or "selenium"
            browser_type: Browser to use
            headless: Run in headless mode
            db: Database session for logging (optional)
            
        Returns:
            Execution result dict
        """
        try:
            logger.info(f"Executing test run {test_run_id}")
            
            # Send log via WebSocket
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id, 
                    "info", 
                    f"Starting test execution with {len(steps)} steps using {framework} on {browser_type}",
                    db=db
                )
            
            # Mark as active
            self.active_executions[test_run_id] = True
            
            # Execute based on framework
            if framework == "playwright":
                result = await self._execute_playwright_test(
                    test_run_id,
                    steps,
                    browser_type,
                    headless,
                    db
                )
            else:
                result = await self._execute_selenium_test(
                    test_run_id,
                    steps,
                    browser_type,
                    db
                )
            
            # Mark as complete
            self.active_executions[test_run_id] = False
            
            logger.info(f"Test run {test_run_id} completed")
            
            # Send completion log
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "info",
                    f"Test execution completed: {result['passed_steps']}/{result['total_steps']} steps passed",
                    db=db
                )
            
            return result
            
        except Exception as e:
            logger.error(f"Test execution failed: {e}")
            
            # Send error log
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "error",
                    f"Test execution failed: {str(e)}",
                    db=db
                )
            
            self.active_executions[test_run_id] = False
            raise
    
    def _validate_test_steps(
        self, 
        steps: List[Dict[str, Any]], 
        test_run_id: int, 
        db: Any = None
    ) -> None:
        """
        Validate test steps before execution.
        Detects common issues like duplicate selectors for input fields.
        
        Args:
            steps: List of test steps
            test_run_id: Test run ID for logging
            db: Database session for logging
        """
        # Track selectors used for type actions
        type_actions = {}  # selector -> list of (step_number, description)
        
        for i, step in enumerate(steps):
            action = step.get("action")
            selector = step.get("selector")
            description = step.get("description", "")
            
            if action == "type" and selector:
                if selector not in type_actions:
                    type_actions[selector] = []
                type_actions[selector].append((i + 1, description))
        
        # Check for duplicate selectors
        for selector, usages in type_actions.items():
            if len(usages) > 1:
                # Same selector used multiple times for type actions - likely a problem
                logger.warning(f"DUPLICATE SELECTOR DETECTED")
                logger.warning(f"   Selector '{selector}' is used {len(usages)} times for type actions:")
                for step_num, desc in usages:
                    logger.warning(f"   - Step {step_num}: {desc}")
                logger.warning(f"   This usually means credentials are being entered into the WRONG fields!")
                logger.warning(f"   Check if the correct form elements were scraped after clicking Sign In/Login button")
                
                # Send warning via WebSocket if available
                if self.websocket_manager:
                    import asyncio
                    asyncio.create_task(
                        self.websocket_manager.send_log(
                            test_run_id,
                            "warning",
                            f"DUPLICATE SELECTOR: '{selector}' used for {len(usages)} different input actions. " +
                            f"This may indicate wrong form fields are being targeted!",
                            db=db
                        )
                    )

    @staticmethod
    def _extract_expanded_group_context(description: str) -> Optional[str]:
        """Extract expanded-group context from gojs selection descriptions."""
        if not description:
            return None

        patterns = [
            r"inside\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
            r"within\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
            r"in\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
            r"inside\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=$|[.,])",
            r"within\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=$|[.,])",
            r"in\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=$|[.,])",
        ]
        for pattern in patterns:
            match = re.search(pattern, description, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return None

    def _normalize_gojs_multiselect_steps_for_execution(self, steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Preserve multiselect behavior for existing saved suites.

        Delegates to shared logic that groups consecutive canvas node selections
        even when only later steps mention the expanded group in their description.
        """
        from src.iqap.infrastructure.ai.utils.gojs_step_normalizer import infer_multiselect_selection_modes

        return infer_multiselect_selection_modes(steps)
    
    async def _execute_playwright_test(
        self,
        test_run_id: int,
        steps: List[Dict[str, Any]],
        browser_type: str,
        headless: bool,
        db: Any = None
    ) -> Dict[str, Any]:
        """
        Execute test using Playwright.
        
        Args:
            test_run_id: Test run ID
            steps: Test steps
            browser_type: Browser type
            headless: Headless mode
            db: Database session for logging
            
        Returns:
            Execution result
        """
        driver = None
        
        # Import TestStep model for database updates
        if db:
            from app.models.models import TestStep as DBTestStep
        
        try:
            # Initialize Playwright driver
            logger.info(f"Initializing {browser_type} browser")
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "info",
                    f"Initializing {browser_type} browser in {'headless' if headless else 'headed'} mode",
                    db=db
                )
            
            driver = PlaywrightDriver(headless=headless)
            await driver.start_browser(browser_type)
            
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "info",
                    f"Browser initialized successfully",
                    db=db
                )
            
            # Send initial browser started message with screenshot
            if self.websocket_manager:
                logger.info(f"Capturing initial screenshot for test run {test_run_id}")
                try:
                    initial_screenshot = await driver.take_screenshot()
                    logger.info(f"Initial screenshot captured (length: {len(initial_screenshot) if initial_screenshot else 0})")
                except Exception as e:
                    logger.error(f"Failed to capture initial screenshot: {e}")
                    import traceback
                    logger.error(traceback.format_exc())
                    initial_screenshot = None
                
                logger.info(f"Sending browser_started message via WebSocket")
                await self.websocket_manager.send_message(
                    test_run_id,
                    "browser_started",
                    {
                        "screenshot": initial_screenshot
                    }
                )
                logger.info(f"browser_started message sent")
            else:
                logger.warning(f"WebSocket manager is None - cannot send screenshots")
            
            passed_steps = 0
            failed_steps = 0

            fallback_target_url = None
            if db:
                try:
                    from app.models.models import TestRun as DBTestRun
                    tr = db.query(DBTestRun).filter(DBTestRun.id == test_run_id).first()
                    if tr and getattr(tr, "target_url", None):
                        fallback_target_url = (tr.target_url or "").strip() or None
                except Exception as e:
                    logger.debug("Could not load TestRun.target_url for goto fallback: %s", e)
            
            # Execution-time normalization for regenerated / legacy suites.
            from src.iqap.infrastructure.ai.utils.gojs_step_normalizer import normalize_gojs_selection_steps

            for step in steps:
                step["_display_description"] = step.get("description")

            steps = normalize_gojs_selection_steps(steps)
            steps = self._normalize_gojs_multiselect_steps_for_execution(steps)

            # Pre-execution validation: Check for duplicate selectors in type actions
            self._validate_test_steps(steps, test_run_id, db)

            def _looks_like_editor_expression(step_value: Any, description_text: str = "") -> bool:
                candidate = f"{step_value or ''} {description_text or ''}".upper()
                expression_markers = [
                    "WHERE ",
                    " SELECT ",
                    " FROM ",
                    " LIKE ",
                    " AND ",
                    " OR ",
                    "!=",
                    ">=",
                    "<=",
                    "<>",
                ]
                quote_count = candidate.count("'")
                has_expression_marker = any(marker in f" {candidate} " for marker in expression_markers)
                return has_expression_marker or quote_count >= 2
            
            # Execute each step
            for i, step in enumerate(steps):
                # Check if test was cancelled
                if not self.active_executions.get(test_run_id, False):
                    logger.info(f"Test run {test_run_id} was cancelled")
                    if self.websocket_manager:
                        await self.websocket_manager.send_log(
                            test_run_id,
                            "warning",
                            f"Test execution cancelled by user",
                            db=db
                        )
                    break
                
                # action = step.get("action")
                # step_id = step.get("id") or (i + 1)  # Use ID if available, fallback to step number
                # description = step.get("description") or action
                # selector = step.get("selector", "")  # For form submission validation
                # value = step.get("value")
                # previous_step = steps[i - 1] if i > 0 else {}

                action = step.get("action")
                step_id = step.get("id") or (i + 1)

                description = (
                    step.get("description")
                    or step.get("_display_description")
                    or action
                    or ""
                )

                description_lower = description.lower()

                selector = step.get("selector", "") or ""
                value = step.get("value")
                previous_step = steps[i - 1] if i > 0 else {}
                


                # EXECUTION-TIME FIX: Convert 'click' to 'click_new_tab' when appropriate
                # This ensures correct action even for pre-generated steps stored in database
                if action == "click":
                    should_convert = False
                    reason = ""
                    
                    # GUARD: Never convert long-running operation buttons to click_new_tab
                    # These buttons (Activate, Run, Historize, etc.) do NOT open new tabs -
                    # they trigger server-side operations and the system waits for completion.
                    long_running_btn_keywords = [
                        'activate-btn', 'activate_btn', 'run-btn', 'run_btn',
                        'historize-btn', 'historize_btn', 'execute-btn', 'execute_btn',
                        'simulate-btn', 'simulate_btn', 'deploy-btn', 'deploy_btn',
                        'publish-btn', 'publish_btn',
                    ]
                    selector_lower_check = (selector or "").lower()
                    is_long_running_btn = any(kw in selector_lower_check for kw in long_running_btn_keywords)
                    
                    if is_long_running_btn:
                        logger.info(f"GUARD: Skipping click→click_new_tab conversion for long-running operation button: {selector}")
                    else:
                        # Tab switching must happen ONLY when THIS step's click opens the new tab
                        # (e.g. Show button, Manage Data button). Never convert based on the NEXT step.
                        # Check 1: CURRENT step description mentions new tab / switching to tab
                        if description:
                            description_lower = description.lower()
                            new_tab_patterns = [
                                'opens a new tab', 'opens new tab', 'in new tab',
                                'opens in new tab', 'opens in a new tab', 'which opens a new tab',
                                'that opens new tab', 'opens popup', 'opens a popup', 'opens in popup',
                                'switch to tab', 'switch to tab1', 'and switch to tab',
                                'and switch to tab1', 'switch to new tab',
                            ]
                            if any(pattern in description_lower for pattern in new_tab_patterns):
                                should_convert = True
                                reason = f"current step description mentions new tab / switch to tab: {description[:50]}"
                        
                        # Check 2: CURRENT step selector is known to open new tab (e.g., manage-data-btn, show button)
                        if not should_convert and selector:
                            selector_lower = selector.lower()
                            new_tab_selectors = [
                                'manage-data', 'open-new-tab', 'new-tab', 'open-popup',
                                'show-btn', 'show_btn',  # Show button opens new tab in this flow
                            ]
                            if any(pattern in selector_lower for pattern in new_tab_selectors):
                                should_convert = True
                                reason = f"selector suggests new tab: {selector[:50]}"
                        
                        if should_convert:
                            logger.info(f"EXECUTION FIX: Converting 'click' → 'click_new_tab' ({reason})")
                            action = "click_new_tab"
                            step["action"] = "click_new_tab"  # Also update the step dict for downstream use
                
                # SKIP REDUNDANT TAB SWITCH: If previous step was click_new_tab (which auto-switches),
                # skip any subsequent "switch tab" step to avoid errors looking for non-existent tab buttons
                if i > 0:
                    prev_step = steps[i - 1]
                    prev_action = prev_step.get("action", "")
                    
                    # Check if this is a redundant tab switch step after click_new_tab
                    is_tab_switch_step = (
                        action == "switch_tab" or 
                        (action == "click" and description and 
                         "switch" in description.lower() and "tab" in description.lower())
                    )
                    
                    if prev_action == "click_new_tab" and is_tab_switch_step:
                        logger.info(f"SKIPPING redundant tab switch step (previous click_new_tab already switched): {description}")
                        
                        # CRITICAL: Add extra wait for the new tab page to fully render
                        # The click_new_tab already waits, but some pages need more time
                        logger.info(f"   Adding extra wait (3s) for new tab page to render...")
                        await asyncio.sleep(3)  # 3 seconds extra wait for JS rendering
                        
                        # Mark step as passed (skipped but successful)
                        if db and step_id:
                            db_step = db.query(DBTestStep).filter(DBTestStep.id == step_id).first()
                            if db_step:
                                db_step.status = "passed"
                                db_step.actual_result = "Skipped - tab switch already done by click_new_tab (waited for page load)"
                                db.commit()
                        
                        if self.websocket_manager:
                            await self.websocket_manager.send_message(
                                test_run_id,
                                "step_update",
                                {
                                    "id": step_id,
                                    "step_number": i + 1,
                                    "action": action,
                                    "status": "passed",
                                    "description": description,
                                    "actual_result": "Skipped - tab switch already done by click_new_tab (waited for page load)"
                                }
                            )
                        
                        passed_steps += 1
                        continue  # Skip to next step
                
                # SELECTOR FIX: Fix incorrect selectors based on description
                # The LLM sometimes generates wrong selectors with unicode icons or wrong text
                if action == "click" and selector and description:
                    original_selector = selector
                    description_lower = description.lower()
                    # SAP/Fiori launchpad tile correction
                    # LLM often generates button[title='...'] even when the clickable tile is an <a>, <div role=button>,
                    # or another UI5 wrapper element.
                    sap_tile_match = re.search(
                        r"click\s+['\"]([^'\"]+)['\"]",
                        description,
                        re.IGNORECASE
                    )

                    if sap_tile_match and selector.startswith("button[title="):
                        tile_text = sap_tile_match.group(1).strip()

                        selector = f"[title='{tile_text}']"
                        step["selector"] = selector

                        logger.info(
                            f"SELECTOR FIX: Replaced overly strict SAP tile selector "
                            f"'{original_selector}' → '{selector}'"
                        )
                    # Fix Add-to-cart selectors
                    # Handles:
                    # - "Add to cart"
                    # - "Add 'heels' to cart"
                    # - button[name='add']
                    # - case-sensitive/incorrect Add to cart selectors
                    # Fix Add-to-cart intent mapped to wrong cart link selector
                    # Example bad generated step:
                    # description = "Add the selected item to the cart"
                    # selector = 'a >> text="My Cart (0)"'
                    is_add_to_cart_intent = (
                        "add to cart" in description_lower
                        or re.search(r"\badd\b.*\bcart\b", description_lower) is not None
                    )

                    is_wrong_cart_selector_for_add = (
                        "my cart" in selector.lower()
                        or "shopping_cart" in selector.lower()
                        or "cart" in selector.lower()
                    )

                    if is_add_to_cart_intent and is_wrong_cart_selector_for_add:
                        selector = "button >> text=/add to cart/i"
                        step["selector"] = selector
                        logger.info(
                            f"SELECTOR FIX: Replaced wrong cart selector for add-to-cart action "
                            f"'{original_selector}' → '{selector}'"
                        )
                    is_add_to_cart_step = (
                        "add to cart" in description_lower
                        or re.search(r"\badd\b.*\bcart\b", description_lower) is not None
                    )

                    is_add_to_cart_selector = (
                        "button[name='add']" in selector
                        or "name='add'" in selector
                        or "text='Add to cart'" in selector
                        or "add" in selector.lower()
                    )

                    if is_add_to_cart_step and is_add_to_cart_selector:
                        selector = "button >> text=/add to cart/i"
                        step["selector"] = selector
                        logger.info(
                            f"SELECTOR FIX: Replaced Add-to-cart selector "
                            f"'{original_selector}' → '{selector}'"
                        )
                    # Fix "Add to cart" selectors
                    # Handles cases like:
                    # - button >> text='Add to cart'
                    # - button[name='add']
                    # - wrong/hallucinated Add to cart selectors
                        if ("add to cart" in description_lower
                                and (
                                    "text='Add to cart'" in selector
                                    or "button[name='add']" in selector
                                    or "name='add'" in selector
                                    or "add" in selector.lower()
                                )
                        ):
                            selector = "button >> text=/add to cart/i"
                            step["selector"] = selector
                            logger.info(
                                f"SELECTOR FIX: Replaced Add to cart selector "
                                f"'{original_selector}' → '{selector}'"
                            )

                    
                    # Check if selector looks suspicious (contains unicode or weird patterns)
                    has_unicode = any(ord(c) > 127 for c in selector)
                    has_weird_text = "text='" in selector and any(c in selector for c in ['', ' 0', '\ue0b1'])
                    
                    # Fix "Add button" selectors
                    if ('add button' in description_lower or 'click add' in description_lower) and (has_unicode or has_weird_text):
                        # Try better selectors for Add dropdown button
                        better_selectors = [
                            "[data-test-id='add-dropdown']",
                            "[title='Add']",
                            "[data-test-id='add-btn']",
                        ]
                        selector = better_selectors[0]  # Use data-test-id first
                        step["selector"] = selector
                        logger.info(f"SELECTOR FIX: Replaced bad selector '{original_selector[:30]}...' → '{selector}' (Add button)")
                    
                    # Fix "Save" button selectors  
                    elif 'save' in description_lower and 'click' in description_lower and (has_unicode or has_weird_text):
                        selector = "[data-test-id='save-btn']"
                        step["selector"] = selector
                        logger.info(f"SELECTOR FIX: Replaced bad selector → '{selector}' (Save button)")
                    
                    # Fix "Delete" button selectors
                    elif 'delete' in description_lower and (has_unicode or has_weird_text):
                        selector = "[data-test-id='delete-btn']"
                        step["selector"] = selector
                        logger.info(f"SELECTOR FIX: Replaced bad selector → '{selector}' (Delete button)")
                
                # EXECUTION FIX: "Wait N seconds" must use wait_time, not wait (element wait)
                # The AI sometimes generates action "wait" with no selector for "Wait 10 seconds"
                # WaitAction requires a selector; WaitTimeAction uses timeout (ms). Convert here.
                if action == "wait":
                    desc = (description or "").lower()
                    has_no_selector = not selector or (isinstance(selector, str) and selector.strip() == "")
                    # Description like "Wait 10 seconds", "wait 5 s", "wait 2000 ms"
                    time_match = re.search(r"wait\s+(?:for\s+)?(\d+)\s*(second|seconds|s|sec|ms|millisecond)?", desc)
                    if has_no_selector and time_match:
                        num = int(time_match.group(1))
                        unit = (time_match.group(2) or "seconds").lower()
                        if unit in ("ms", "millisecond", "milliseconds"):
                            timeout_ms = num
                        else:
                            timeout_ms = num * 1000
                        action = "wait_time"
                        step["action"] = "wait_time"
                        step["timeout"] = timeout_ms
                        logger.info(f"EXECUTION FIX: Converted 'wait' → 'wait_time' (timeout={timeout_ms}ms) for '{description}'")
                    elif has_no_selector:
                        # No selector and no time pattern: default to wait_time 1000ms to avoid failure
                        action = "wait_time"
                        step["action"] = "wait_time"
                        step["timeout"] = 1000
                        logger.info(f"EXECUTION FIX: Converted 'wait' (no selector) → 'wait_time' (timeout=1000ms)")
                
                # EXECUTION FIX: Optional banner dismiss — correct selector + fast timeout
                if action == "click_if_present" and description:
                    from src.iqap.infrastructure.ai.providers.base_provider import (
                        apply_natural_language_selector_override,
                    )
                    current_sel = selector or ""
                    fixed_sel = apply_natural_language_selector_override(
                        description, current_sel, step.get("value")
                    )
                    if fixed_sel != current_sel:
                        step["selector"] = fixed_sel
                        selector = fixed_sel
                        logger.info(
                            f"BANNER SELECTOR FIX: '{current_sel}' → '{fixed_sel}' "
                            f"for '{description}'"
                        )
                    # DB default timeout (30000ms) makes optional steps wait ~1 minute
                    if step.get("timeout"):
                        step.pop("timeout", None)

                # EXECUTION FIX: Natural-language overrides (e.g. name field in AG-Grid dialog)
                if action in ("type", "click") and description and selector:
                    from src.iqap.infrastructure.ai.providers.base_provider import (
                        apply_natural_language_selector_override,
                    )
                    fixed_sel = apply_natural_language_selector_override(
                        description, selector, step.get("value")
                    )
                    if fixed_sel != selector:
                        step["selector"] = fixed_sel
                        selector = fixed_sel
                        logger.info(
                            f"SELECTOR OVERRIDE AT EXECUTION: '{selector}' for '{description}'"
                        )

                # EXECUTION FIX: After clicking "Edit Calculation", SQL/formula text must go to Monaco,
                # not a generic dropdown text field that may also be visible on the page.
                if (
                    action == "type"
                    and selector
                    and "dropdown-text-field" in selector
                    and _looks_like_editor_expression(value, description)
                ):
                    previous_description = str(previous_step.get("description", "")).lower()
                    previous_selector = str(previous_step.get("selector", "")).lower()
                    if "edit calculation" in previous_description or "edit calculation" in previous_selector:
                        step["selector"] = ".monaco-scrollable-element.editor-scrollable"
                        selector = step["selector"]
                        logger.info(
                            "EXECUTION FIX: Redirecting SQL/formula typing from dropdown field to Monaco editor "
                            "after Edit Calculation click"
                        )
                
                logger.info(
                    f"Prepared step {i+1}: action={action}, "
                    f"selector={selector}, description={description[:100]}"
                )
                logger.info(f"Step {i+1}/{len(steps)}: {action}")
                
                # Send step start log
                if self.websocket_manager:
                    await self.websocket_manager.send_log(
                        test_run_id,
                        "info",
                        f"Executing step {i+1}/{len(steps)}: {description}",
                        step_id=step_id,
                        db=db
                    )
                
                # Update step status to "running" in database
                actual_step_number = i + 1  # Default to loop counter
                if db and step_id:
                    db_step = db.query(DBTestStep).filter(DBTestStep.id == step_id).first()
                    if db_step:
                        db_step.status = "running"
                        actual_step_number = db_step.step_number  # Use the database step number
                        db.commit()
                        logger.debug(f"Updated step {step_id} (step_number={actual_step_number}) status to running in database")
                
                # Notify via WebSocket if available
                if self.websocket_manager:
                    await self.websocket_manager.send_message(
                        test_run_id,
                        "step_update",
                        {
                            "id": step_id,
                            "step_number": actual_step_number,  # Use database step_number
                            "action": action,
                            "status": "running",
                            "description": step.get("_display_description") or step.get("description"),
                            "test_case_group": step.get("test_case_group"),
                            "test_case_type": step.get("test_case_type")
                        }
                    )
                
                # Execute action (with self-healing if enabled)
                try:
                    exec_step = step
                    if action == "goto" and fallback_target_url:
                        exec_step = {**step, "fallback_url": fallback_target_url}
                    result = await driver.execute_action(
                        action_name=action,
                        **exec_step
                    )
                    
                    # SELF-HEALING INTEGRATION
                    # If action failed and self-healing is enabled, attempt to heal
                    if not result.success and db:
                        # Check if self-healing is enabled for this test run
                        from app.models.models import TestRun as DBTestRun
                        test_run = db.query(DBTestRun).filter(DBTestRun.id == test_run_id).first()
                        
                        if test_run and test_run.enable_self_healing:
                            selector = step.get("selector")
                            
                            # Only attempt healing for selector-based actions with healable errors
                            if selector and is_healable_error(result.message):
                                logger.info(f"Self-healing enabled - attempting to heal failed step {step_id}")
                                
                                # Send log to user
                                if self.websocket_manager:
                                    await self.websocket_manager.send_log(
                                        test_run_id,
                                        "info",
                                        f"Attempting self-healing for selector: {selector}",
                                        step_id=step_id,
                                        db=db
                                    )
                                
                                try:
                                    # Import self-healing service
                                    import sys
                                    from pathlib import Path
                                    sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))
                                    from app.services.self_healing_service import SelfHealingService
                                    
                                    # Get LLM config for self-healing agent
                                    # Don't include api_key so it falls back to environment variables
                                    llm_config = {
                                        "provider": self.llm_provider._provider_type if hasattr(self.llm_provider, '_provider_type') else "groq"
                                    }
                                    
                                    # Initialize self-healing service
                                    healing_service = SelfHealingService(db=db, llm_config=llm_config)
                                    
                                    # Get page context for healing
                                    current_url = driver.page.url if driver.page else None
                                    
                                    # Get page structure using driver's thread-safe scrape method
                                    page_elements = {}
                                    html_summary = ""
                                    try:
                                        # Use driver's scrape_page_elements() which properly handles threading
                                        scraped_data = await driver.scrape_page_elements()
                                        if scraped_data and scraped_data.get("elements"):
                                            elements = scraped_data["elements"]
                                            inputs = elements.get("inputs", [])
                                            buttons = elements.get("buttons", [])
                                            page_elements = {
                                                "inputs": inputs,
                                                "buttons": buttons,
                                                "title": scraped_data.get("title", "")
                                            }
                                            logger.debug(f"Extracted page elements: {len(inputs)} inputs, {len(buttons)} buttons")
                                            
                                            # Format elements for AI
                                            html_summary += "**Inputs on page:**\n"
                                            for inp in inputs[:10]:  # Limit to first 10
                                                inp_selector = inp.get('selector', '')
                                                inp_type = inp.get('type', 'text')
                                                html_summary += f"- {inp_type} input: {inp_selector}\n"
                                            
                                            html_summary += "\n**Buttons on page:**\n"
                                            for btn in buttons[:10]:  # Limit to first 10
                                                btn_selector = btn.get('selector', '')
                                                text = btn.get('text', '')[:30] if btn.get('text') else ''
                                                html_summary += f"- button: {btn_selector} (text: '{text}')\n"
                                    except Exception as e:
                                        logger.debug(f"Could not extract page elements: {e}")
                                    
                                    page_context = {
                                        "url": current_url,
                                        "html": html_summary,  # Formatted element summary for AI
                                        "title": page_elements.get('title', '') if page_elements else "",
                                        "selector_type": "css" if selector.startswith("#") or selector.startswith(".") else "xpath",
                                        "action": action,
                                        "error": result.message
                                    }
                                    logger.info(f"Prepared healing context for {action} on {selector}")
                                    
                                    # Attempt healing (pass driver so it can test selectors on actual page)
                                    healing_result = await healing_service.attempt_healing(
                                        test_run_id=test_run_id,
                                        test_step_id=step_id,
                                        original_selector=selector,
                                        action_type=action,
                                        failure_reason=result.message,
                                        page_context=page_context,
                                        page_handler=driver  # Pass driver so healing can test selectors
                                    )
                                    
                                    # If healing succeeded, check approval configuration
                                    if healing_result.get("success") and healing_result.get("healed_selector"):
                                        healed_selector = healing_result["healed_selector"]
                                        logger.info(f"Self-healing successful! Found working selector: {healed_selector}")
                                        
                                        # Check if manual approval is required
                                        healing_config = test_run.self_healing_config if test_run else None
                                        require_approval = healing_config.require_manual_approval if healing_config else False
                                        
                                        if require_approval:
                                            # Manual approval required - save but don't apply
                                            logger.info(f"Manual approval required - saving healing suggestion for review")
                                            if self.websocket_manager:
                                                await self.websocket_manager.send_log(
                                                    test_run_id,
                                                    "info",
                                                    f"Self-healing found fix (requires approval): {healed_selector}",
                                                    step_id=step_id,
                                                    db=db
                                                )
                                            # Healing event already saved by SelfHealingService with status="pending"
                                            # Don't retry - let the step remain failed for review
                                            logger.info(f"Step will remain failed until healing is approved")
                                        else:
                                            # Auto-approval - apply healing immediately (default behavior)
                                            logger.info(f"Auto-approval enabled - applying healed selector immediately")
                                            if self.websocket_manager:
                                                await self.websocket_manager.send_log(
                                                    test_run_id,
                                                    "success",
                                                    f"Self-healing succeeded! Found working selector: {healed_selector}",
                                                    step_id=step_id,
                                                    db=db
                                                )
                                            
                                            # Retry action with healed selector
                                            step_with_healed_selector = step.copy()
                                            step_with_healed_selector["selector"] = healed_selector
                                            if action == "type":
                                                # Healed typing steps must prove the text actually landed.
                                                step_with_healed_selector["strict_verify_input"] = True
                                            if action == "goto" and fallback_target_url:
                                                step_with_healed_selector["fallback_url"] = fallback_target_url
                                            
                                            logger.info(f"Retrying action with healed selector...")
                                            result = await driver.execute_action(
                                                action_name=action,
                                                **step_with_healed_selector
                                            )
                                            
                                            if result.success:
                                                logger.info(f"Action succeeded after self-healing!")
                                                
                                                # Note: self_healing_service already updated the test step if auto_update was enabled
                                                # We just need to notify the user via WebSocket
                                                auto_updated = healing_result.get("auto_applied", False)
                                                healing_event_id = healing_result.get("healing_event_id")
                                                
                                                if self.websocket_manager:
                                                    if auto_updated:
                                                        # Test step was auto-updated by healing service
                                                        await self.websocket_manager.send_log(
                                                            test_run_id,
                                                            "info",
                                                            f"Test script updated: '{selector}' → '{healed_selector}'",
                                                            step_id=step_id,
                                                            db=db
                                                        )
                                                        # Send a special notification about the selector update
                                                        await self.websocket_manager.send_message(
                                                            test_run_id,
                                                            "selector_updated",
                                                            {
                                                                "step_id": step_id,
                                                                "old_selector": selector,
                                                                "new_selector": healed_selector,
                                                                "action": action,
                                                                "auto_updated": True,
                                                                "healing_event_id": healing_event_id,
                                                                "requires_review": False
                                                            }
                                                        )
                                                    else:
                                                        # Auto-update disabled - healing succeeded but needs manual approval
                                                        logger.info(f"Auto-update disabled - healing requires manual approval")
                                                        await self.websocket_manager.send_log(
                                                            test_run_id,
                                                            "warning",
                                                            f"Self-healing found working selector '{healed_selector}' but requires manual approval",
                                                            step_id=step_id,
                                                            db=db
                                                        )
                                                        await self.websocket_manager.send_message(
                                                            test_run_id,
                                                            "selector_healed_needs_approval",
                                                            {
                                                                "step_id": step_id,
                                                                "old_selector": selector,
                                                                "new_selector": healed_selector,
                                                                "action": action,
                                                                "healing_event_id": healing_event_id,
                                                                "requires_review": True,
                                                                "message": "Self-healing found a working selector. Please review and approve to update your test."
                                                            }
                                                        )
                                                    
                                                    await self.websocket_manager.send_log(
                                                        test_run_id,
                                                        "success",
                                                        f"Step succeeded after self-healing!",
                                                        step_id=step_id,
                                                        db=db
                                                    )
                                            else:
                                                logger.warning(
                                                    f"Action still failed even after self-healing: {result.message}"
                                                )
                                    else:
                                        logger.warning(f"Self-healing could not find a working selector")
                                        if self.websocket_manager:
                                            await self.websocket_manager.send_log(
                                                test_run_id,
                                                "warning",
                                                f"Self-healing could not find a working selector",
                                                step_id=step_id,
                                                db=db
                                            )
                                
                                except Exception as healing_error:
                                    logger.error(f"Self-healing failed with error: {healing_error}")
                                    import traceback
                                    logger.error(traceback.format_exc())
                                    if self.websocket_manager:
                                        await self.websocket_manager.send_log(
                                            test_run_id,
                                            "error",
                                            f"Self-healing error: {str(healing_error)}",
                                            step_id=step_id,
                                            db=db
                                        )
                            else:
                                if not selector:
                                    logger.info(f"Skipping self-healing - step has no selector")
                                else:
                                    logger.info(f"Skipping self-healing - error is not healable: {result.message}")
                        else:
                            logger.debug(f"Self-healing not enabled for test run {test_run_id}")
                    
                    # FORM SUBMISSION VALIDATION
                    # If action succeeded but was a form submit, verify the form actually submitted
                    form_validation_warning = None
                    if result.success and is_form_submit_action(action, selector, description):
                        logger.info(f"Validating form submission for: {selector}")
                        validation_result = await validate_form_submission(driver, selector, logger)
                        
                        if not validation_result["valid"]:
                            form_validation_warning = validation_result["warning"]
                            logger.warning(form_validation_warning)
                            
                            # Mark as failed since form didn't actually submit
                            result.success = False
                            result.message = form_validation_warning
                            
                            if self.websocket_manager:
                                await self.websocket_manager.send_log(
                                    test_run_id,
                                    "warning",
                                    form_validation_warning,
                                    step_id=step_id,
                                    db=db
                                )
                    
                    # TOGGLE/EXPAND BUTTON VALIDATION
                    # If action succeeded but was a toggle/expand button, verify expected elements are visible
                    toggle_info = is_toggle_expand_click(action, selector, description)
                    if result.success and toggle_info["is_toggle"]:
                        logger.info(f"Validating toggle/expand click for: {selector} (pattern: {toggle_info.get('pattern_name', 'unknown')})")
                        toggle_validation = await validate_toggle_click(
                            driver, 
                            selector, 
                            toggle_info["expected_elements"], 
                            logger
                        )
                        
                        if not toggle_validation["valid"]:
                            toggle_warning = toggle_validation["warning"]
                            logger.warning(toggle_warning)
                            
                            # Mark as failed since toggle didn't reveal expected elements
                            result.success = False
                            result.message = toggle_warning
                            
                            if self.websocket_manager:
                                await self.websocket_manager.send_log(
                                    test_run_id,
                                    "warning",
                                    toggle_warning,
                                    step_id=step_id,
                                    db=db
                                )
                    
                    # Update step status in database
                    if db and step_id:
                        db_step = db.query(DBTestStep).filter(DBTestStep.id == step_id).first()
                        if db_step:
                            db_step.status = "passed" if result.success else "failed"
                            db_step.actual_result = result.message
                            db_step.error_message = result.message if not result.success else None
                            db_step.executed_at = datetime.now(UTC)
                            db.commit()
                            logger.debug(f"Updated step {step_id} status to {'passed' if result.success else 'failed'} in database")
                    
                    if result.success:
                        passed_steps += 1
                        # Send success log
                        if self.websocket_manager:
                            await self.websocket_manager.send_log(
                                test_run_id,
                                "info",
                                f"Step {i+1} completed successfully: {result.message}",
                                step_id=step_id,
                                db=db
                            )
                    else:
                        failed_steps += 1
                        # Send failure log
                        if self.websocket_manager:
                            await self.websocket_manager.send_log(
                                test_run_id,
                                "warning",
                                f"Step {i+1} failed: {result.message}",
                                step_id=step_id,
                                db=db
                            )
                        
                        # Check if we should stop on failure
                        should_stop = await self._should_stop_on_failure(test_run_id, db)
                        if should_stop:
                            logger.info(f"Stop-on-failure enabled - stopping test execution after step {i+1}")
                            if self.websocket_manager:
                                await self.websocket_manager.send_log(
                                    test_run_id,
                                    "warning",
                                    f"Stop-on-failure: Test execution stopped after step {i+1} failed",
                                    step_id=step_id,
                                    db=db
                                )
                            
                            # Mark remaining steps as skipped
                            if db:
                                remaining_steps = steps[i+1:]
                                for remaining_step in remaining_steps:
                                    remaining_step_id = remaining_step.get("id")
                                    if remaining_step_id:
                                        db_remaining_step = db.query(DBTestStep).filter(DBTestStep.id == remaining_step_id).first()
                                        if db_remaining_step and db_remaining_step.status == "pending":
                                            db_remaining_step.status = "skipped"
                                            db_remaining_step.error_message = "Skipped due to stop-on-failure"
                                db.commit()
                            break  # Exit the step execution loop
                    
                    # Add a small delay for visual feedback in browser preview
                    # This makes execution easier to follow without slowing down too much
                    await asyncio.sleep(0.8)  # 800ms delay for better visibility
                    
                    # Capture screenshot after action
                    try:
                        logger.debug(f"Capturing screenshot after step {i+1}")
                        screenshot = await driver.take_screenshot()
                        logger.debug(f"Screenshot captured (length: {len(screenshot) if screenshot else 0})")
                        
                        # Get current URL for baseline matching
                        current_url = driver.page.url if driver.page else None
                        
                        # Save screenshot to database
                        if screenshot and db:
                            try:
                                from app.models.models import Screenshot as DBScreenshot
                                
                                db_screenshot = DBScreenshot(
                                    test_run_id=test_run_id,
                                    test_step_id=step_id,
                                    base64_data=screenshot.encode('utf-8') if isinstance(screenshot, str) else screenshot,
                                    capture_type="step",
                                    filename=f"step_{i+1}_screenshot.png",
                                    current_url=current_url  # Save the URL where screenshot was taken
                                )
                                db.add(db_screenshot)
                                db.commit()
                                logger.debug(f"Screenshot saved to database for step {step_id} at URL: {current_url}")
                            except Exception as save_error:
                                logger.warning(f"Failed to save screenshot to database: {save_error}")
                                db.rollback()
                        
                        # Perform visual regression check if enabled
                        if screenshot and db and current_url:
                            await self._perform_visual_regression_check(
                                test_run_id=test_run_id,
                                step_id=step_id,
                                screenshot=screenshot,
                                current_url=current_url,
                                db=db
                            )
                                
                    except Exception as e:
                        logger.warning(f"Failed to capture screenshot: {e}")
                        import traceback
                        logger.warning(traceback.format_exc())
                        screenshot = None
                    
                    # Notify result with screenshot
                    if self.websocket_manager:
                        logger.debug(f"Sending step_completed message with screenshot")
                        await self.websocket_manager.send_message(
                            test_run_id,
                            "step_update",
                            {
                                "id": step_id,
                                "step_number": actual_step_number,  # Use database step_number
                                "action": action,
                                "status": "completed" if result.success else "failed",
                                "success": result.success,
                                "message": result.message,
                                "screenshot": screenshot,
                                "description": step.get("_display_description") or step.get("description"),
                                "test_case_group": step.get("test_case_group"),
                                "test_case_type": step.get("test_case_type")
                            }
                        )
                    else:
                        logger.warning(f"WebSocket manager is None")
                    
                except Exception as step_error:
                    failed_steps += 1
                    logger.error(f"Step {i+1} failed: {step_error}")
                    
                    # Update step status in database
                    if db and step_id:
                        db_step = db.query(DBTestStep).filter(DBTestStep.id == step_id).first()
                        if db_step:
                            db_step.status = "failed"
                            db_step.error_message = str(step_error)
                            db_step.executed_at = datetime.now(UTC)
                            db.commit()
                            logger.debug(f"Updated step {step_id} status to failed in database")
                    
                    # Send error log
                    if self.websocket_manager:
                        await self.websocket_manager.send_log(
                            test_run_id,
                            "error",
                            f"Step {i+1} failed with error: {str(step_error)}",
                            step_id=step_id,
                            db=db
                        )
                    
                    # Try to capture screenshot even on failure
                    try:
                        screenshot = await driver.take_screenshot()
                        
                        # Get current URL for baseline matching
                        current_url = driver.page.url if driver.page else None
                        
                        # Save error screenshot to database
                        if screenshot and db:
                            try:
                                from app.models.models import Screenshot as DBScreenshot
                                
                                db_screenshot = DBScreenshot(
                                    test_run_id=test_run_id,
                                    test_step_id=step_id,
                                    base64_data=screenshot.encode('utf-8') if isinstance(screenshot, str) else screenshot,
                                    capture_type="error",
                                    filename=f"step_{i+1}_error_screenshot.png",
                                    current_url=current_url  # Save the URL where screenshot was taken
                                )
                                db.add(db_screenshot)
                                db.commit()
                                logger.debug(f"Error screenshot saved to database for step {step_id} at URL: {current_url}")
                            except Exception as save_error:
                                logger.warning(f"Failed to save error screenshot to database: {save_error}")
                                db.rollback()
                        
                        # Perform visual regression check even on failures
                        if screenshot and db and current_url:
                            await self._perform_visual_regression_check(
                                test_run_id=test_run_id,
                                step_id=step_id,
                                screenshot=screenshot,
                                current_url=current_url,
                                db=db
                            )
                                
                    except Exception as e:
                        logger.warning(f"Failed to capture screenshot: {e}")
                        screenshot = None
                    
                    if self.websocket_manager:
                        await self.websocket_manager.send_message(
                            test_run_id,
                            "step_update",
                            {
                                "id": step_id,
                                "step_number": actual_step_number,  # Use database step_number
                                "action": action,
                                "status": "failed",
                                "error_message": str(step_error),
                                "screenshot": screenshot,
                                "description": step.get("_display_description") or step.get("description"),
                                "test_case_group": step.get("test_case_group"),
                                "test_case_type": step.get("test_case_type")
                            }
                        )
            
            return {
                "success": failed_steps == 0,
                "total_steps": len(steps),
                "passed_steps": passed_steps,
                "failed_steps": failed_steps
            }
            
        finally:
            if driver:
                # Save console logs, network requests, page source, and browser state before closing
                try:
                    # Capture page source and browser state before closing (async methods)
                    page_source = await driver.capture_page_source()
                    browser_state = await driver.capture_browser_state()
                    
                    # Get previously collected data
                    console_logs = driver.get_console_logs()
                    network_requests = driver.get_network_requests()
                    
                    # Store in file system for RCA to access
                    import json
                    from pathlib import Path
                    
                    storage_path = Path("uploads/test_execution_data")
                    storage_path.mkdir(parents=True, exist_ok=True)
                    
                    # Save console logs
                    if console_logs:
                        console_file = storage_path / f"console_logs_{test_run_id}.json"
                        with open(console_file, 'w', encoding='utf-8') as f:
                            json.dump(console_logs, f, indent=2, ensure_ascii=False)
                        logger.info(f"Saved {len(console_logs)} console logs to {console_file}")
                    
                    # Save network requests
                    if network_requests:
                        network_file = storage_path / f"network_requests_{test_run_id}.json"
                        with open(network_file, 'w', encoding='utf-8') as f:
                            json.dump(network_requests, f, indent=2, ensure_ascii=False)
                        logger.info(f"Saved {len(network_requests)} network requests to {network_file}")
                    
                    # Save page source
                    if page_source:
                        page_source_file = storage_path / f"page_source_{test_run_id}.html"
                        with open(page_source_file, 'w', encoding='utf-8') as f:
                            f.write(page_source)
                        logger.info(f"Saved page source ({len(page_source)} chars) to {page_source_file}")
                    
                    # Save browser state
                    if browser_state:
                        browser_state_file = storage_path / f"browser_state_{test_run_id}.json"
                        with open(browser_state_file, 'w', encoding='utf-8') as f:
                            json.dump(browser_state, f, indent=2, ensure_ascii=False)
                        logger.info(f"Saved browser state to {browser_state_file}")
                    
                    # Save API requests to database if API testing is enabled
                    if db and network_requests:
                        logger.info(f"Checking API testing status for test run {test_run_id}")
                        logger.info(f"Total network requests captured: {len(network_requests)}")
                        await self._save_api_requests_to_database(
                            test_run_id, 
                            network_requests, 
                            browser_state, 
                            db
                        )
                    elif not network_requests:
                        logger.warning(f"No network requests captured for test run {test_run_id}")
                    elif not db:
                        logger.warning(f"Database session not available for test run {test_run_id}")
                        
                except Exception as e:
                    logger.error(f"Failed to save test execution data: {e}")
                    import traceback
                    logger.error(traceback.format_exc())
                
                await driver.stop_browser()
    
    async def _execute_selenium_test(
        self,
        test_run_id: int,
        steps: List[Dict[str, Any]],
        browser_type: str,
        db: Any = None
    ) -> Dict[str, Any]:
        """
        Execute test using Selenium.
        
        Args:
            test_run_id: Test run ID
            steps: Test steps
            browser_type: Browser type
            db: Database session for logging
            
        Returns:
            Execution result
        """
        # TODO: Implement Selenium execution
        logger.warning("Selenium execution not yet implemented in new architecture")
        
        if self.websocket_manager:
            await self.websocket_manager.send_log(
                test_run_id,
                "warning",
                "Selenium execution not yet implemented in new architecture",
                db=db
            )
        
        return {
            "success": False,
            "total_steps": len(steps),
            "passed_steps": 0,
            "failed_steps": len(steps),
            "message": "Selenium execution not yet implemented"
        }
    
    def is_test_running(self, test_run_id: int) -> bool:
        """Check if test is currently running."""
        return self.active_executions.get(test_run_id, False)
    
    def cancel_test(self, test_run_id: int) -> bool:
        """Cancel running test."""
        if test_run_id in self.active_executions:
            self.active_executions[test_run_id] = False
            logger.info(f"Test run {test_run_id} cancelled")
            return True
        return False
    
    async def _is_relevant_api(self, url: str, request_data: Dict[str, Any]) -> bool:
        """
        Use LLM to determine if an API is relevant for testing.
        Filters out tracking, analytics, telemetry, and other non-critical endpoints.
        """
        try:
            # Quick pattern-based filtering first (faster)
            irrelevant_patterns = [
                'google-analytics', 'googletagmanager', 'facebook.com/tr',
                'doubleclick', 'analytics', 'tracking', 'telemetry',
                'hotjar', 'mixpanel', 'segment.io', 'amplitude',
                'sentry.io', 'bugsnag', 'logrocket', 'fullstory',
                '/track', '/event', '/ping', '/beacon', '/collect',
                'ads', 'adservice', 'advertising'
            ]
            
            url_lower = url.lower()
            if any(pattern in url_lower for pattern in irrelevant_patterns):
                return False
            
            # For performance, skip LLM for obvious API endpoints
            relevant_patterns = ['/api/', '/v1/', '/v2/', '/rest/', '/graphql', '/data/']
            if any(pattern in url_lower for pattern in relevant_patterns):
                return True
            
            # Use LLM for ambiguous cases (optional - can be disabled for performance)
            # Uncomment below to enable LLM-based filtering
            # if self.llm_provider:
            #     prompt = f"""Determine if this API endpoint is relevant for functional testing:
            #     URL: {url}
            #     Method: {request_data.get('method', 'GET')}
            #     
            #     Is this a critical business API that should be tested? Answer only 'yes' or 'no'.
            #     Exclude tracking, analytics, ads, telemetry, and monitoring endpoints."""
            #     
            #     response = await self.llm_provider.generate_text(prompt)
            #     return 'yes' in response.lower()
            
            # Default: include the API (conservative approach)
            return True
            
        except Exception as e:
            logger.error(f"Error in API relevance check: {e}")
            return True  # Include by default if check fails
    
    async def _save_api_requests_to_database(
        self,
        test_run_id: int,
        network_requests: List[Dict[str, Any]],
        browser_state: Optional[Dict[str, Any]],
        db: Any
    ) -> None:
        """
        Save captured API requests to database for API testing feature.
        
        Args:
            test_run_id: Test run ID
            network_requests: List of captured network requests
            browser_state: Browser state with cookies, etc.
            db: Database session
        """
        try:
            from app.models.models import TestRun
            
            # Check if API testing is enabled for this test run
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
            if not test_run or not test_run.enable_api_testing:
                logger.debug(f"API testing not enabled for test run {test_run_id}, skipping API capture")
                return
            
            # Filter to only Fetch/XHR requests (actual API calls)
            # Exclude static resources like images, CSS, JS, fonts, etc.
            static_extensions = {
                '.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico', '.webp',  # Images
                '.css', '.scss', '.sass', '.less',  # Styles
                '.js', '.jsx', '.ts', '.tsx', '.map',  # Scripts
                '.woff', '.woff2', '.ttf', '.eot', '.otf',  # Fonts
                '.mp4', '.webm', '.mp3', '.wav',  # Media
                '.pdf', '.zip', '.tar', '.gz'  # Documents/Archives
            }
            
            api_requests = []
            for req in network_requests:
                resource_type = req.get('request', {}).get('resource_type', '').lower()
                url = req.get('request', {}).get('url', '')
                
                # Only include fetch/xhr requests
                if resource_type not in ['fetch', 'xhr', 'xmlhttprequest']:
                    continue
                
                # Exclude requests to static resources by URL extension
                if any(url.lower().endswith(ext) for ext in static_extensions):
                    continue
                
                # Exclude common static resource patterns
                if any(pattern in url.lower() for pattern in ['/static/', '/assets/', '/_next/', '/chunks/']):
                    continue
                
                # LLM-based intelligent filtering (exclude tracking, analytics, etc.)
                if not await self._is_relevant_api(url, req.get('request', {})):
                    logger.debug(f"Filtered out non-relevant API: {url}")
                    continue
                
                # Include this as a valid API request
                api_requests.append(req)
            
            if not api_requests:
                logger.info(f"No API requests found to save for test run {test_run_id}")
                return
            
            logger.info(f"Saving {len(api_requests)} API requests to database for test run {test_run_id}")
            
            # Import API testing service
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
            from app.services.api_testing_service import ApiTestingService
            
            # Prepare environment data from browser state
            environment_data = None
            if browser_state:
                environment_data = {
                    'cookies': browser_state.get('cookies', []),
                    'localStorage': browser_state.get('localStorage', {}),
                    'sessionStorage': browser_state.get('sessionStorage', {}),
                    'userAgent': browser_state.get('userAgent', ''),
                    'headers': {
                        'User-Agent': browser_state.get('userAgent', ''),
                    }
                }
            
            # Create API session with captured requests
            service = ApiTestingService()
            session = await service.create_session_from_captured_data(
                db=db,
                test_run_id=test_run_id,
                session_name=f"Test Run #{test_run_id} - {test_run.target_url}",
                api_requests_data=api_requests,
                environment_data=environment_data
            )
            
            logger.info(f"Saved API session {session.id} with {len(api_requests)} requests")
            
            # Send WebSocket notification
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "info",
                    f"Captured {len(api_requests)} API requests for testing",
                    db=db
                )
            
        except Exception as e:
            logger.error(f"Failed to save API requests to database: {e}")
            import traceback
            logger.error(traceback.format_exc())
            # Don't fail the test if API capture fails
    
    async def _perform_visual_regression_check(
        self,
        test_run_id: int,
        step_id: int,
        screenshot: str,
        current_url: str,
        db: Any
    ) -> None:
        """
        Perform visual regression check against matching baselines.
        
        Args:
            test_run_id: Test run ID
            step_id: Test step ID
            screenshot: Screenshot as base64 string
            current_url: Current URL
            db: Database session
        """
        try:
            # Check if visual regression is enabled for this test run
            from app.models.models import TestRun, VisualBaseline
            from urllib.parse import urlparse
            
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
            if not test_run or not test_run.enable_visual_regression:
                return
            
            logger.info(f"Visual regression enabled - looking for matching baselines for {current_url}")
            
            # Extract domain from current URL
            try:
                parsed_url = urlparse(current_url)
                target_domain = parsed_url.netloc or current_url
            except Exception as e:
                logger.warning(f"Failed to parse URL {current_url}: {e}")
                target_domain = current_url
            
            # Find matching baselines for this URL
            # Strategy: Match by EXACT URL first, then by URL pattern, then by domain
            # This ensures we only compare screenshots from the same page
            
            logger.info(f"Searching for baselines matching URL: {current_url}")
            
            # Priority 1: Exact URL match (most specific)
            exact_url_baselines = db.query(VisualBaseline).filter(
                VisualBaseline.is_active == True,
                VisualBaseline.url_pattern == current_url
            ).order_by(VisualBaseline.created_at.desc()).all()
            
            # Priority 2: URL pattern contains current URL (partial match)
            pattern_baselines = []
            if not exact_url_baselines:
                pattern_baselines = db.query(VisualBaseline).filter(
                    VisualBaseline.is_active == True,
                    VisualBaseline.url_pattern.contains(current_url)
                ).order_by(VisualBaseline.created_at.desc()).all()
            
            # Priority 3: Same domain (least specific, only if above fail)
            domain_baselines = []
            if not exact_url_baselines and not pattern_baselines:
                domain_baselines = db.query(VisualBaseline).filter(
                    VisualBaseline.is_active == True,
                    VisualBaseline.target_domain == target_domain
                ).order_by(VisualBaseline.created_at.desc()).all()
            
            # Use the most specific matches found
            if exact_url_baselines:
                matching_baselines = exact_url_baselines
                match_type = "exact URL"
                logger.info(f"Found {len(matching_baselines)} baseline(s) with EXACT URL match")
            elif pattern_baselines:
                matching_baselines = pattern_baselines
                match_type = "URL pattern"
                logger.info(f"Found {len(matching_baselines)} baseline(s) with URL PATTERN match")
            elif domain_baselines:
                matching_baselines = domain_baselines
                match_type = "domain"
                logger.info(f"Found {len(matching_baselines)} baseline(s) with DOMAIN match")
            else:
                logger.info(f"No matching baselines found for {current_url}")
                if self.websocket_manager:
                    await self.websocket_manager.send_log(
                        test_run_id,
                        "info",
                        f"No visual baselines found for {current_url}",
                        step_id=step_id,
                        db=db
                    )
                return
            
            # If multiple baselines match, optionally filter by test_suite_id
            test_run = db.query(TestRun).filter(TestRun.id == test_run_id).first()
            if len(matching_baselines) > 1 and test_run and hasattr(test_run, 'test_suite_id'):
                suite_filtered = [b for b in matching_baselines if b.test_suite_id == test_run.test_suite_id]
                if suite_filtered:
                    matching_baselines = suite_filtered
                    logger.info(f"Filtered to {len(matching_baselines)} baseline(s) matching test suite")
            
            # BEST STRATEGY: Match baselines by URL + ACTION + SELECTOR
            # This is:
            # - Deterministic (simple database query, no comparisons needed)
            # - Fast (O(1) lookup with indexed query)
            # - Semantic (matches by "what it does", not "when it does it")
            # - Robust (works regardless of step count or LLM variations)
            # - Accurate (cannot match wrong page state by accident)
            #
            # Example:
            #   Baseline: url=/login, action=fill, selector=#email
            #   Current: url=/login, action=fill, selector=#email
            #   Match: YES! (Same page state)
            #
            if len(matching_baselines) > 1 and step_id:
                from app.models.models import TestStep
                current_step = db.query(TestStep).filter(TestStep.id == step_id).first()
                
                if current_step and current_step.action:
                    current_action = current_step.action
                    current_selector = current_step.selector
                    
                    logger.info(f"Multiple baselines for {current_url}")
                    logger.info(f"   Matching by: action='{current_action}', selector='{current_selector}'")
                    
                    # Match by action + selector (most precise)
                    if current_selector:
                        action_selector_match = [
                            b for b in matching_baselines 
                            if b.action == current_action and b.selector == current_selector
                        ]
                        if action_selector_match:
                            matching_baselines = action_selector_match
                            logger.info(f"Found {len(matching_baselines)} baseline(s) matching action+selector")
                        else:
                            # Try action only (less precise but better than nothing)
                            action_only_match = [
                                b for b in matching_baselines 
                                if b.action == current_action
                            ]
                            if action_only_match:
                                matching_baselines = action_only_match
                                logger.info(f"Found {len(matching_baselines)} baseline(s) matching action only")
                            else:
                                logger.warning(f"No baselines match action='{current_action}', selector='{current_selector}'")
                                logger.warning(f"   Skipping comparison to avoid false positives")
                                return  # Don't compare with wrong baseline!
                    else:
                        # No selector, match by action only
                        action_only_match = [
                            b for b in matching_baselines 
                            if b.action == current_action
                        ]
                        if action_only_match:
                            matching_baselines = action_only_match
                            logger.info(f"Found {len(matching_baselines)} baseline(s) matching action")
                        else:
                            logger.warning(f"No baselines match action='{current_action}'")
                            logger.warning(f"   Using most recent baseline as fallback")
                            matching_baselines = [matching_baselines[0]]
                else:
                    logger.warning(f"Current step has no action/selector info")
                    logger.info(f"   Using most recent baseline")
                    matching_baselines = [matching_baselines[0]]
            elif len(matching_baselines) > 1:
                # No step info, use most recent
                logger.info(f"Multiple baselines found, using most recent")
                matching_baselines = [matching_baselines[0]]
            
            logger.info(f"Final: Using {len(matching_baselines)} baseline(s) ({match_type} match) for {current_url}")
            
            # SMART BASELINE MATCHING:
            # If multiple baselines match, find the MOST SIMILAR one using quick hash comparison
            # This handles cases where page content naturally varies (dynamic content, A/B testing, etc.)
            # We compare against the best match to reduce false positives
            
            if len(matching_baselines) > 1:
                logger.info(f"Multiple baselines found, performing smart matching to find best candidate...")
                
                import sys
                from pathlib import Path
                sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))
                from iqap.infrastructure.imaging import VisualRegressionService
                import base64
                
                vr_service = VisualRegressionService()
                current_bytes = base64.b64decode(screenshot)
                
                # Calculate quick similarity score for each baseline
                baseline_similarities = []
                for baseline in matching_baselines:
                    try:
                        # Quick hash-based similarity (fast, O(1))
                        current_hash = vr_service.generate_image_hash(current_bytes)
                        baseline_hash = baseline.screenshot_hash
                        
                        # Simple hash similarity (0-100%)
                        # If hashes match exactly: 100%, otherwise check hamming distance
                        if current_hash == baseline_hash:
                            hash_similarity = 100.0
                        else:
                            # Calculate hamming distance between hashes
                            hash_diff = sum(c1 != c2 for c1, c2 in zip(current_hash, baseline_hash))
                            hash_similarity = max(0, 100 - (hash_diff / len(current_hash) * 100))
                        
                        baseline_similarities.append({
                            'baseline': baseline,
                            'similarity': hash_similarity,
                            'size_diff': abs(len(current_bytes) - len(baseline.baseline_screenshot))
                        })
                        
                        logger.info(f"  Baseline {baseline.id} ({baseline.baseline_name}): {hash_similarity:.1f}% hash similarity")
                        
                    except Exception as e:
                        logger.warning(f"Failed to calculate similarity for baseline {baseline.id}: {e}")
                        # Fallback: use this baseline anyway
                        baseline_similarities.append({
                            'baseline': baseline,
                            'similarity': 0,
                            'size_diff': 0
                        })
                
                # Sort by similarity (highest first), then by size difference (smallest first)
                baseline_similarities.sort(key=lambda x: (-x['similarity'], x['size_diff']))
                
                # Use the most similar baseline
                best_match = baseline_similarities[0]
                matching_baselines = [best_match['baseline']]
                
                logger.info(f"Selected best matching baseline: {best_match['baseline'].baseline_name} "
                           f"(hash similarity: {best_match['similarity']:.1f}%, size diff: {best_match['size_diff']} bytes)")
            
            # Send log about starting visual regression
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "info",
                    f"Running visual regression analysis against {len(matching_baselines)} baseline(s)",
                    step_id=step_id,
                    db=db
                )
            
            # Import visual regression service (if not already imported)
            import sys
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))
            from iqap.infrastructure.imaging import VisualRegressionService
            
            vr_service = VisualRegressionService()
            
            # Perform analysis against each matching baseline
            regressions_detected = 0
            for baseline in matching_baselines:
                try:
                    logger.info(f"Comparing against baseline: {baseline.baseline_name}")
                    
                    result = await vr_service.analyze_visual_regression(
                        db=db,
                        test_run_id=test_run_id,
                        baseline_id=baseline.id,
                        current_screenshot_base64=screenshot,
                        config_id=test_run.visual_regression_config_id,
                        step_id=step_id
                    )
                    
                    if result['status'] == 'detected':
                        regressions_detected += 1
                        logger.warning(
                            f"Visual regression detected! "
                            f"Similarity: {result['similarity_score']}%, "
                            f"Difference: {result['difference_percentage']}%, "
                            f"Severity: {result['severity']}"
                        )
                        
                        # Send warning log
                        if self.websocket_manager:
                            await self.websocket_manager.send_log(
                                test_run_id,
                                "warning",
                                f"Visual regression detected in baseline '{baseline.baseline_name}': "
                                f"{result['difference_percentage']}% different ({result['severity']} severity)",
                                step_id=step_id,
                                db=db
                            )
                    else:
                        logger.info(f"Visual regression passed for baseline '{baseline.baseline_name}'")
                        
                        # Send success log
                        if self.websocket_manager:
                            await self.websocket_manager.send_log(
                                test_run_id,
                                "info",
                                f"Visual regression passed for baseline '{baseline.baseline_name}' "
                                f"({result['similarity_score']}% similar)",
                                step_id=step_id,
                                db=db
                            )
                    
                except Exception as analysis_error:
                    logger.error(f"Visual regression analysis failed for baseline {baseline.id}: {analysis_error}")
                    if self.websocket_manager:
                        await self.websocket_manager.send_log(
                            test_run_id,
                            "error",
                            f"Visual regression analysis failed for baseline '{baseline.baseline_name}': {str(analysis_error)}",
                            step_id=step_id,
                            db=db
                        )
            
            # Summary log
            if regressions_detected > 0:
                logger.warning(f"{regressions_detected} visual regression(s) detected at step {step_id}")
            else:
                logger.info(f"All visual regression checks passed at step {step_id}")
            
        except Exception as e:
            logger.error(f"Visual regression check failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            # Don't fail the test if visual regression check fails
            if self.websocket_manager:
                await self.websocket_manager.send_log(
                    test_run_id,
                    "warning",
                    f"Visual regression check failed: {str(e)}",
                    step_id=step_id,
                    db=db
                )

