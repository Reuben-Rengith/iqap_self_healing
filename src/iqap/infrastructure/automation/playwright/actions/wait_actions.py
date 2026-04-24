"""
Wait Actions

Waiting and synchronization actions.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class WaitAction(IBrowserAction):
    """Wait for element to be visible."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("WaitAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 30000)
        state = kwargs.get('state', 'visible')  # visible, attached, detached, hidden
        start_time = time.time()
        
        try:
            logger.info(f"Waiting for {selector} (state: {state})")
            page.wait_for_selector(selector, state=state, timeout=timeout)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Element found ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Found {selector}",
                data={"selector": selector, "state": state},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Element {selector} not found: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class WaitTimeAction(IBrowserAction):
    """Wait for specified time."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # More lenient validation - we'll use a default if no value provided
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        # Accept both 'duration' and 'timeout' for flexibility
        # Handle None values gracefully with a default of 1000ms (1 second)
        duration_val = kwargs.get('duration')
        timeout_val = kwargs.get('timeout')
        
        if duration_val is not None:
            duration_ms = int(duration_val)
        elif timeout_val is not None:
            duration_ms = int(timeout_val)
        else:
            # Default to 1 second if no duration specified
            duration_ms = 1000
            logger.warning(f"No duration/timeout specified for wait_time, using default {duration_ms}ms")
        start_time = time.time()
        
        try:
            logger.info(f"Waiting for {duration_ms}ms")
            time.sleep(duration_ms / 1000)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Wait complete")
            return ActionResult.success_result(
                message=f"Waited for {duration_ms}ms",
                data={"duration_ms": duration_ms},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Wait failed: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class WaitForTextAction(IBrowserAction):
    """Wait for specific text to appear on page."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # Accept both 'text' (correct) and 'value' (legacy) for backward compatibility
        if 'text' not in kwargs and 'value' not in kwargs:
            raise ValueError("WaitForTextAction requires 'text' or 'value' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        # Accept both 'text' (correct) and 'value' (legacy) for backward compatibility
        text = kwargs.get('text') or kwargs.get('value')
        
        # Handle None or empty text
        if not text:
            logger.error("WaitForTextAction: text parameter is None or empty")
            return ActionResult.failure_result(
                message="Text parameter is None or empty",
                execution_time_ms=0
            )
        
        timeout = kwargs.get('timeout') or 30000  # Ensure timeout is never None
        selector = kwargs.get('selector')  # Optional: wait for text in specific element
        start_time = time.time()
        
        try:
            logger.info(f"Waiting for text: '{text[:50]}'...")
            if selector:
                logger.info(f"   In element: {selector}")
            
            # If selector is provided, look for text in that specific element
            if selector:
                try:
                    # Wait for the element first
                    element = page.wait_for_selector(selector, timeout=timeout, state='visible')
                    if element:
                        # Check if text is in the element
                        element_text = element.text_content() or ''
                        if text.lower() in element_text.lower():
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            logger.info(f"Text found in element ({execution_time_ms}ms)")
                            return ActionResult.success_result(
                                message=f"Found text in {selector}: {text[:30]}...",
                                data={"text": text, "selector": selector, "match_type": "element"},
                                execution_time_ms=execution_time_ms
                            )
                        else:
                            raise Exception(f"Text '{text}' not found in element {selector}")
                except Exception as e:
                    logger.warning(f"Failed to find text in selector {selector}: {e}")
                    # Fall through to page-wide search
            
            # Try exact match first with shorter timeout
            try:
                page.wait_for_selector(f"text={text}", timeout=min(5000, timeout))
                execution_time_ms = int((time.time() - start_time) * 1000)
                logger.info(f"Text found (exact match, {execution_time_ms}ms)")
                return ActionResult.success_result(
                    message=f"Found text: {text[:30]}...",
                    data={"text": text, "match_type": "exact"},
                    execution_time_ms=execution_time_ms
                )
            except:
                # If exact match fails, try partial match with remaining timeout
                remaining_timeout = timeout - int((time.time() - start_time) * 1000)
                if remaining_timeout > 0:
                    logger.info(f"Exact match failed, trying case-insensitive match...")
                    try:
                        # Use regex for case-insensitive matching
                        page.wait_for_selector(f"text=/{text}/i", timeout=remaining_timeout)
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        logger.info(f"Text found (case-insensitive match, {execution_time_ms}ms)")
                        return ActionResult.success_result(
                            message=f"Found text (case-insensitive): {text[:30]}...",
                            data={"text": text, "match_type": "case_insensitive"},
                            execution_time_ms=execution_time_ms
                        )
                    except:
                        # Last resort: check if text exists in page content
                        logger.info(f"Selector match failed, checking page content...")
                        page_text = page.text_content('body')
                        if page_text and text.lower() in page_text.lower():
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            logger.info(f"Text found in page content ({execution_time_ms}ms)")
                            return ActionResult.success_result(
                                message=f"Found text in page: {text[:30]}...",
                                data={"text": text, "match_type": "page_content"},
                                execution_time_ms=execution_time_ms
                            )
                        else:
                            # Get visible text for debugging
                            visible_text_sample = page_text[:200] if page_text else "No text found"
                            logger.warning(f"   Page content sample: {visible_text_sample}...")
                            raise Exception(f"Text '{text}' not found anywhere on page")
                else:
                    raise Exception("Timeout waiting for text")
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.warning(f"Text not found after {execution_time_ms}ms: {str(e)}")
            return ActionResult.failure_result(
                message=f"Text not found: '{text[:50]}' - {str(e)}",
                execution_time_ms=execution_time_ms
            )


class WaitForUrlAction(IBrowserAction):
    """Wait for URL to contain specific text."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # Accept both 'url_part' (correct) and 'value' (from AI) for flexibility
        if 'url_part' not in kwargs and 'value' not in kwargs:
            raise ValueError("WaitForUrlAction requires 'url_part' or 'value' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        # Accept both 'url_part' and 'value' for backward compatibility
        url_part = kwargs.get('url_part') or kwargs.get('value', '')
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Waiting for URL containing: {url_part}")
            page.wait_for_url(f"**{url_part}**", timeout=timeout)
            execution_time_ms = int((time.time() - start_time) * 1000)
            current_url = page.url
            
            logger.info(f"URL matches ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"URL contains {url_part}",
                data={"url": current_url, "url_part": url_part},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"URL did not match: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class WaitForPageLoadAction(IBrowserAction):
    """
    Wait for page to fully load (DOM ready + optional network idle).
    
    This action waits for:
    1. DOM to be fully loaded (required)
    2. Network to be idle (optional - many SPAs have constant background activity)
    
    Use this for instructions like:
    - "Wait until the page loads"
    - "Wait for page to load"
    - "Wait for dashboard to load"
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # No required parameters - page load is automatic
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Waiting for page to fully load...")
            
            # First wait for DOM to be ready (this is the primary check)
            page.wait_for_load_state('domcontentloaded', timeout=timeout)
            logger.debug("   DOM content loaded")
            
            # Then wait for 'load' event (images, stylesheets, etc.)
            page.wait_for_load_state('load', timeout=timeout)
            logger.debug("   Load event fired")
            
            # Try networkidle with a shorter timeout (5 seconds)
            # Many SPAs have constant background activity so this may timeout - that's OK
            try:
                page.wait_for_load_state('networkidle', timeout=5000)
                logger.debug("   Network idle")
            except Exception:
                # Network not idle is fine for SPAs with background activity
                logger.debug("   Network still active (common for SPAs) - continuing")
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            current_url = page.url
            
            logger.info(f"Page fully loaded ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Page loaded: {current_url}",
                data={"url": current_url, "load_state": "complete"},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.warning(f"Page load timeout after {execution_time_ms}ms: {str(e)}")
            return ActionResult.failure_result(
                message=f"Page load timeout: {str(e)}",
                execution_time_ms=execution_time_ms
            )

