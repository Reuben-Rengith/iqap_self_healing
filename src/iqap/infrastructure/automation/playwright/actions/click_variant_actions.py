"""
Click Variant Actions

Additional click action types: ClickIfPresent, DoubleClick, RightClick, Hover.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class ClickIfPresentAction(IBrowserAction):
    """
    Click action that succeeds even if element is not found.
    
    Use this for optional elements like:
    - Info bars / notification banners
    - Cookie consent dialogs
    - "What's new" popups
    - Any element that may or may not appear
    
    Returns success with a message if element was clicked or skipped.
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("ClickIfPresentAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 3000)  # Short timeout for optional elements
        start_time = time.time()
        
        try:
            logger.info(f"Clicking if present: {selector}")
            
            # First check if element exists and is visible
            try:
                locator = page.locator(selector).first
                
                # FIX: Use wait_for with state="visible" to properly wait for element
                # This handles banners/dialogs that appear with animation delay
                # The is_visible() method returns immediately without waiting
                try:
                    locator.wait_for(state="visible", timeout=timeout)
                    is_visible = True
                    logger.info(f"   Element became visible within {timeout}ms")
                except Exception:
                    # Element didn't become visible within timeout - check if it exists but hidden
                    is_visible = False
                    try:
                        # Quick check if element is in DOM but just not visible
                        locator.wait_for(state="attached", timeout=500)
                        logger.info(f"   Element exists in DOM but not visible")
                    except Exception:
                        logger.info(f"   Element not found in DOM")
                
                if is_visible:
                    # Element found and visible, try to click it
                    locator.scroll_into_view_if_needed()
                    page.wait_for_timeout(100)
                    locator.click(timeout=timeout)
                    
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.info(f"Clicked optional element ({execution_time_ms}ms)")
                    return ActionResult.success_result(
                        message=f"Clicked {selector}",
                        data={"selector": selector, "element_found": True, "action_taken": "clicked"},
                        execution_time_ms=execution_time_ms
                    )
                else:
                    # Element not visible within timeout
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.info(f"Optional element not visible, skipping ({execution_time_ms}ms)")
                    return ActionResult.success_result(
                        message=f"Element {selector} not visible - skipped (optional)",
                        data={"selector": selector, "element_found": False, "action_taken": "skipped"},
                        execution_time_ms=execution_time_ms
                    )
                    
            except Exception as check_error:
                # Element doesn't exist - this is fine for optional elements
                execution_time_ms = int((time.time() - start_time) * 1000)
                logger.info(f"Optional element not found, skipping ({execution_time_ms}ms)")
                return ActionResult.success_result(
                    message=f"Element {selector} not found - skipped (optional)",
                    data={"selector": selector, "element_found": False, "action_taken": "skipped"},
                    execution_time_ms=execution_time_ms
                )
                
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            # Even on error, we don't fail for optional elements
            logger.warning(f"Error during optional click (continuing): {e}")
            return ActionResult.success_result(
                message=f"Optional element {selector} - action skipped due to: {str(e)[:50]}",
                data={"selector": selector, "element_found": False, "action_taken": "skipped", "reason": str(e)[:100]},
                execution_time_ms=execution_time_ms
            )


class DoubleClickAction(IBrowserAction):
    """Double-click action."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("DoubleClickAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 10000)  # Reduced from 30s to 10s
        start_time = time.time()
        
        try:
            logger.info(f"Double-clicking: {selector}")
            
            # Verify element is visible before double-clicking
            try:
                locator = page.locator(selector).first
                locator.wait_for(state="attached", timeout=5000)
                locator.scroll_into_view_if_needed()
                page.wait_for_timeout(100)
                
                is_visible = locator.is_visible(timeout=2000)
                if not is_visible:
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.error(f"Element {selector} is NOT visible - cannot double-click")
                    return ActionResult.failure_result(
                        message=f"Element {selector} is not visible on page - double-click would not work",
                        execution_time_ms=execution_time_ms
                    )
            except Exception as pre_error:
                logger.debug(f"   Pre-click preparation: {pre_error}")
            
            page.dblclick(selector, timeout=timeout)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Double-clicked successfully ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Double-clicked {selector}",
                data={"selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to double-click {selector}: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class RightClickAction(IBrowserAction):
    """Right-click (context menu) action."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("RightClickAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 10000)  # Reduced from 30s to 10s
        start_time = time.time()
        
        try:
            logger.info(f"Right-clicking: {selector}")
            
            # Verify element is visible before right-clicking
            try:
                locator = page.locator(selector).first
                locator.wait_for(state="attached", timeout=5000)
                locator.scroll_into_view_if_needed()
                page.wait_for_timeout(100)
                
                is_visible = locator.is_visible(timeout=2000)
                if not is_visible:
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.error(f"Element {selector} is NOT visible - cannot right-click")
                    return ActionResult.failure_result(
                        message=f"Element {selector} is not visible on page - right-click would not work",
                        execution_time_ms=execution_time_ms
                    )
            except Exception as pre_error:
                logger.debug(f"   Pre-click preparation: {pre_error}")
            
            page.click(selector, button="right", timeout=timeout)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Right-clicked successfully ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Right-clicked {selector}",
                data={"selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to right-click {selector}: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class HoverAction(IBrowserAction):
    """Hover over element action."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("HoverAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 10000)  # Reduced from 30s to 10s
        start_time = time.time()
        
        try:
            logger.info(f"Hovering over: {selector}")
            
            # Verify element is visible before hovering
            try:
                locator = page.locator(selector).first
                locator.wait_for(state="attached", timeout=5000)
                locator.scroll_into_view_if_needed()
                page.wait_for_timeout(100)
                
                is_visible = locator.is_visible(timeout=2000)
                if not is_visible:
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.error(f"Element {selector} is NOT visible - cannot hover")
                    return ActionResult.failure_result(
                        message=f"Element {selector} is not visible on page - hover would not work",
                        execution_time_ms=execution_time_ms
                    )
            except Exception as pre_error:
                logger.debug(f"   Pre-hover preparation: {pre_error}")
            
            page.hover(selector, timeout=timeout)
            time.sleep(0.5)  # Wait for hover effects
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Hovered successfully ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Hovered over {selector}",
                data={"selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to hover over {selector}: {str(e)}",
                execution_time_ms=execution_time_ms
            )
