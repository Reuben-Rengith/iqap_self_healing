"""Integration of self-healing into test execution."""

import logging
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from app.services.self_healing_service import SelfHealingService

logger = logging.getLogger(__name__)


class SelfHealingIntegration:
    """
    Integration layer for self-healing in test execution.
    
    This class provides a wrapper around test step execution that automatically
    attempts self-healing when a step fails due to element not found errors.
    """
    
    def __init__(self, db: Session, llm_config: Optional[Dict[str, Any]] = None):
        self.db = db
        self.healing_service = SelfHealingService(db=db, llm_config=llm_config)
    
    async def execute_step_with_healing(
        self,
        test_run_id: int,
        test_step_id: int,
        step_executor_func: callable,
        step: Dict[str, Any],
        page_context: Dict[str, Any],
        max_healing_retries: int = 1
    ) -> Dict[str, Any]:
        """
        Execute a test step with self-healing capability.
        
        Args:
            test_run_id: Test run ID
            test_step_id: Test step ID
            step_executor_func: Function that executes the step (returns result dict)
            step: Step data dict with action, selector, etc.
            page_context: Current page context (HTML, URL, etc.)
            max_healing_retries: Maximum number of healing attempts
            
        Returns:
            Result dict with success status and healing information
        """
        action = step.get("action", "")
        #selector = step.get("selector", "")
        selector = step.get("selector") or step.get("target") or step.get("text") or step.get("label")
        
        # Execute the step normally first
        logger.info(f"Executing step {test_step_id}: {action}")
        result = await step_executor_func(step)
        
        # If successful, return immediately
        if result.get("success", False):
            logger.info(f"Step {test_step_id} succeeded")
            return {
                "success": True,
                "result": result,
                "healed": False
            }
        
        # Check if this is an element-related error that could benefit from healing
        error_message = result.get("error", "") or result.get("message", "")
        if not self._is_healable_error(error_message, action):
            logger.info(f"Step {test_step_id} failed but error is not healable: {error_message}")
            return {
                "success": False,
                "result": result,
                "healed": False,
                "reason": "Error not healable"
            }
        
        # If selector-based action failed, attempt healing
        if not selector:
            logger.info(f"Step {test_step_id} failed but has no selector to heal")
            return {
                "success": False,
                "result": result,
                "healed": False,
                "reason": "No selector to heal"
            }
        
        logger.info(f"Attempting self-healing for step {test_step_id}")
        
        healing_attempts = 0
        while healing_attempts < max_healing_retries:
            healing_attempts += 1
            
            # Attempt healing
            # healing_result = await self.healing_service.attempt_healing(
            #     test_run_id=test_run_id,
            #     test_step_id=test_step_id,
            #     original_selector=selector,
            #     action_type=action,
            #     failure_reason=error_message,
            #     page_context=page_context
            # )
            healing_result = await self.healing_service.attempt_healing(
                test_run_id=test_run_id,
                test_step_id=test_step_id,
                original_selector=selector,
                action_type=action,
                failure_reason=error_message,
                page_context=page_context,
                page_handler=page_handler
            )
            
            # If healing failed, return failure
            if not healing_result.get("success", False):
                logger.warning(f"Healing attempt {healing_attempts} failed for step {test_step_id}")
                if healing_attempts >= max_healing_retries:
                    return {
                        "success": False,
                        "result": result,
                        "healed": False,
                        "healing_attempted": True,
                        "healing_result": healing_result
                    }
                continue  # Try again
            
            # If healing succeeded, retry the step with new selector
            healed_selector = healing_result.get("healed_selector")
            if not healed_selector:
                logger.warning(f"Healing succeeded but no selector returned")
                return {
                    "success": False,
                    "result": result,
                    "healed": False,
                    "healing_attempted": True,
                    "healing_result": healing_result
                }
            
            logger.info(f"Healing succeeded with selector: {healed_selector}")
            
            # Update step with healed selector and retry
            healed_step = step.copy()
            healed_step["selector"] = healed_selector
            
            logger.info(f"Retrying step {test_step_id} with healed selector")
            retry_result = await step_executor_func(healed_step)
            
            # If retry succeeded, return success
            if retry_result.get("success", False):
                logger.info(f"Step {test_step_id} succeeded after healing")
                return {
                    "success": True,
                    "result": retry_result,
                    "healed": True,
                    "healing_result": healing_result,
                    "original_selector": selector,
                    "healed_selector": healed_selector
                }
            
            logger.warning(f"Step {test_step_id} still failed after healing")
            
            # If auto-apply is disabled, don't retry further
            if healing_result.get("requires_approval", True):
                logger.info("Healing requires approval, stopping retry attempts")
                return {
                    "success": False,
                    "result": retry_result,
                    "healed": False,
                    "healing_attempted": True,
                    "healing_result": healing_result,
                    "requires_approval": True
                }
        
        # All healing attempts exhausted
        logger.warning(f"All {healing_attempts} healing attempts exhausted for step {test_step_id}")
        return {
            "success": False,
            "result": result,
            "healed": False,
            "healing_attempted": True,
            "healing_attempts": healing_attempts
        }
    
    # def _is_healable_error(self, error_message: str, action: str) -> bool:
    #     """
    #     Check if an error is healable (element-related).
        
    #     Args:
    #         error_message: Error message from failed step
    #         action: Action type that failed
            
    #     Returns:
    #         True if error is healable
    #     """
    #     # Check if action requires selector
    #     selector_actions = ["click", "type", "fill", "select", "hover", "check", "uncheck", "clear"]
    #     if action.lower() not in selector_actions:
    #         return False
        
    #     # Check error message for element-related issues
    #     healable_keywords = [
    #         "element not found",
    #         "element not visible",
    #         "element not attached",
    #         "no such element",
    #         "unable to locate element",
    #         "could not find element",
    #         "selector did not match",
    #         "timeout waiting for selector",
    #         "waiting for selector",
    #         "target closed",
    #         "element is not visible"
    #     ]
        
    #     error_lower = error_message.lower()
    #     return any(keyword in error_lower for keyword in healable_keywords)
    
    def _is_healable_error(self, error_message: str, action: str) -> bool:
        #selector_actions = [
        #    "click", "type", "fill", "select", "hover",
        #    "check", "uncheck", "clear", "dblclick", "double_click"
        #]
        selector_actions = [
            "click", "fill", "type", "select", "hover",
            "check", "uncheck", "clear", "dblclick",
            "press", "wait", "verify"
        ]
        ACTION_ALIASES = {
            "set": "fill",
            "set_value": "fill",
            "input": "fill",
            "enter_text": "fill",
            "type_text": "fill",
            "select_option": "select",
            "doubleclick": "dblclick",
            "double_click": "dblclick",
            "tap": "click",
            "press": "press",
            "wait_for_selector": "wait",
            "assert_visible": "verify",
            "verify_visible": "verify"
        }

        #action_lower = action.lower()
        action_lower = action.lower().strip()
        action_lower = ACTION_ALIASES.get(action_lower, action_lower)

        error_lower = (error_message or "").lower()
        logger.info(f"[SelfHealingCheck] action={action_lower}")
        logger.info(f"[SelfHealingCheck] error={error_lower[:500]}")

        if action_lower not in selector_actions:
            logger.info(f"[SelfHealingCheck] Not healable: unsupported action={action_lower}")
            return False

        healable_keywords = [
            "element not found",
            "element not visible",
            "element not attached",
            "no such element",
            "unable to locate element",
            "could not find element",
            "selector did not match",
            "timeout waiting for selector",
            "waiting for selector",

        # Playwright-specific
            "waiting for locator",
            "locator.click",
            "locator.fill",
            "locator.hover",
            "locator.check",
            "locator.dblclick",
            "timeout",
            "timeout 30000ms exceeded",
            "strict mode violation",

        # Selenium-style
            "nosuchelementexception",
            "staleelementreferenceexception",
            "elementclickinterceptedexception",
        ]
        if "timeout" in error_lower and ("selector" in error_lower or "locator" in error_lower or "element" in error_lower):
            return True
        matched = [kw for kw in healable_keywords if kw in error_lower]

        if matched:
            logger.info(f"[SelfHealingCheck] Healable error matched: {matched}")
            return True

        logger.info("[SelfHealingCheck] Not healable: no keyword matched")
        return False


    # def get_page_context(self, page: Any) -> Dict[str, Any]:
    #     """
    #     Extract page context for healing.
        
    #     Args:
    #         page: Browser page object (Playwright or Selenium)
            
    #     Returns:
    #         Dict with page context
    #     """
    #     context = {
    #         "url": "",
    #         "title": "",
    #         "html": "",
    #         "attributes": {},
    #         "element_type": ""
    #     }
        
    #     try:
    #         # Try to get URL
    #         if hasattr(page, "url"):
    #             context["url"] = page.url
    #         elif hasattr(page, "current_url"):
    #             context["url"] = page.current_url
            
    #         # Try to get title
    #         if hasattr(page, "title"):
    #             title = page.title()
    #             context["title"] = title if isinstance(title, str) else ""
            
    #         # Try to get page HTML
    #         if hasattr(page, "content"):
    #             html = page.content()
    #             context["html"] = html if isinstance(html, str) else ""
    #         elif hasattr(page, "page_source"):
    #             context["html"] = page.page_source
            
    #     except Exception as e:
    #         logger.warning(f"Error extracting page context: {e}")
        
    #     return context

    async def get_page_context(self, page: Any) -> Dict[str, Any]:
        context = {
            "url": "",
            "title": "",
            "html": "",
            "attributes": {},
            "element_type": "",
            "element_text": ""
        }

        try:
            if hasattr(page, "url"):
                context["url"] = page.url
            elif hasattr(page, "current_url"):
                context["url"] = page.current_url

            if hasattr(page, "title"):
                title = page.title()
                if hasattr(title, "__await__"):
                    title = await title
                context["title"] = title or ""

            if hasattr(page, "content"):
                html = page.content()
                if hasattr(html, "__await__"):
                    html = await html
                context["html"] = html or ""
            elif hasattr(page, "page_source"):
                context["html"] = page.page_source or ""

        except Exception as e:
            logger.warning(f"Error extracting page context: {e}")

        return context


# async def execute_with_self_healing(
#     test_run_id: int,
#     test_step_id: int,
#     step_executor_func: callable,
#     step: Dict[str, Any],
#     page: Any,
#     db: Session,
#     llm_config: Optional[Dict[str, Any]] = None
# ) -> Dict[str, Any]:
# async def execute_step_with_healing(
#     self,
#     test_run_id: int,
#     test_step_id: int,
#     step_executor_func: callable,
#     step: Dict[str, Any],
#     page_context: Dict[str, Any],
#     page_handler: Any = None,
#     max_healing_retries: int = 1
# ) -> Dict[str, Any]:
    """
    Convenience function to execute a step with self-healing.
    
    Args:
        test_run_id: Test run ID
        test_step_id: Test step ID  
        step_executor_func: Function that executes the step
        step: Step data
        page: Browser page object
        db: Database session
        llm_config: LLM configuration
        
    Returns:
        Result dict with success and healing info
    """
    # integration = SelfHealingIntegration(db=db, llm_config=llm_config)
    
    # # Extract page context
    # page_context = integration.get_page_context(page)
    
    # Execute with healing
    # return await integration.execute_step_with_healing(
    #     test_run_id=test_run_id,
    #     test_step_id=test_step_id,
    #     step_executor_func=step_executor_func,
    #     step=step,
    #     page_context=page_context
    # )
    # return await integration.execute_step_with_healing(
    #     test_run_id=test_run_id,
    #     test_step_id=test_step_id,
    #     step_executor_func=step_executor_func,
    #     step=step,
    #     page_context=page_context,
    #     page_handler=page
    # )
async def execute_with_self_healing(
    test_run_id: int,
    test_step_id: int,
    step_executor_func: callable,
    step: Dict[str, Any],
    page: Any,
    db: Session,
    llm_config: Optional[Dict[str, Any]] = None,
    max_healing_retries: int = 1
) -> Dict[str, Any]:

    integration = SelfHealingIntegration(db=db, llm_config=llm_config)

    page_context = await integration.get_page_context(page)

    return await integration.execute_step_with_healing(
        test_run_id=test_run_id,
        test_step_id=test_step_id,
        step_executor_func=step_executor_func,
        step=step,
        page_context=page_context,
        page_handler=page,
        max_healing_retries=max_healing_retries
    )
