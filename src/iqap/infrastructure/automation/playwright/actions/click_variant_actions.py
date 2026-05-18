"""
Click Variant Actions

Additional click action types: ClickIfPresent, DoubleClick, RightClick, Hover.
"""
import time
import logging
from typing import Any, List
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)

# Optional clicks must stay fast — DB steps often carry default_timeout_ms (30000)
OPTIONAL_CLICK_DEFAULT_TIMEOUT_MS = 3000
OPTIONAL_CLICK_MAX_TIMEOUT_MS = 5000


def _optional_click_timeout_ms(kwargs: dict) -> int:
    raw = kwargs.get("timeout")
    if raw is None:
        return OPTIONAL_CLICK_DEFAULT_TIMEOUT_MS
    try:
        return min(int(raw), OPTIONAL_CLICK_MAX_TIMEOUT_MS)
    except (TypeError, ValueError):
        return OPTIONAL_CLICK_DEFAULT_TIMEOUT_MS


def _is_banner_dismiss_selector(selector: str) -> bool:
    s = selector.lower()
    return (
        "banner-cancel" in s
        or s.endswith("-banner-cancel']")
        or "help4-close" in s
        or "help4-control-infobar" in s
    )


def _banner_cancel_selectors(selector: str) -> List[str]:
    """Split comma-separated CSS OR lists into individual selectors."""
    if "," not in selector:
        return [selector]
    return [part.strip() for part in selector.split(",") if part.strip()]


# Max dismiss attempts when multiple SAP banners stack on one page
MAX_STACKED_BANNER_DISMISSALS = 5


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
    
    def _try_click_selector(self, page: Page, selector: str, timeout_ms: int) -> bool:
        locator = page.locator(selector).first
        try:
            locator.wait_for(state="visible", timeout=timeout_ms)
        except Exception:
            logger.info(f"   Optional element not visible within {timeout_ms}ms: {selector}")
            return False

        locator.scroll_into_view_if_needed()
        page.wait_for_timeout(100)
        click_timeout = min(timeout_ms, 3000)
        # SAP banner dismiss controls are often icon spans, not buttons
        locator.click(timeout=click_timeout, force=True)
        page.wait_for_timeout(200)
        try:
            if not locator.is_visible(timeout=500):
                logger.info(f"   Banner dismiss control hidden after click: {selector}")
        except Exception:
            pass
        return True

    def _dismiss_stacked_banners(self, page: Page, selector: str, timeout_ms: int) -> List[str]:
        """Dismiss every visible SAP *-banner-cancel control (handles stacked banners)."""
        clicked: List[str] = []
        per_attempt_timeout = min(timeout_ms, 2000)
        for _ in range(MAX_STACKED_BANNER_DISMISSALS):
            target = None
            try:
                all_matches = page.locator(selector)
                for i in range(all_matches.count()):
                    candidate = all_matches.nth(i)
                    if candidate.is_visible(timeout=300):
                        target = candidate
                        break
            except Exception:
                break
            if target is None:
                break
            try:
                target.wait_for(state="visible", timeout=per_attempt_timeout)
                test_id = target.get_attribute("data-test-id") or selector
                target.scroll_into_view_if_needed()
                page.wait_for_timeout(100)
                target.click(timeout=min(per_attempt_timeout, 3000), force=True)
                page.wait_for_timeout(200)
                clicked.append(test_id)
                logger.info(f"   Dismissed banner: {test_id}")
            except Exception as err:
                logger.info(f"   Stacked banner click failed: {err}")
                break
        return clicked

    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout_ms = _optional_click_timeout_ms(kwargs)
        start_time = time.time()
        selectors_to_try = _banner_cancel_selectors(selector)
        
        try:
            logger.info(
                f"Clicking if present ({len(selectors_to_try)} selector(s), "
                f"timeout={timeout_ms}ms): {selector}"
            )

            # Wildcard / banner-dismiss: close ALL visible stacked banners in one step
            if len(selectors_to_try) == 1 and _is_banner_dismiss_selector(selectors_to_try[0]):
                dismissed = self._dismiss_stacked_banners(page, selectors_to_try[0], timeout_ms)
                execution_time_ms = int((time.time() - start_time) * 1000)
                if dismissed:
                    logger.info(
                        f"Dismissed {len(dismissed)} banner(s) ({execution_time_ms}ms): "
                        f"{dismissed}"
                    )
                    return ActionResult.success_result(
                        message=f"Dismissed banner(s): {', '.join(dismissed)}",
                        data={
                            "selector": selector,
                            "element_found": True,
                            "action_taken": "clicked",
                            "banners_dismissed": dismissed,
                        },
                        execution_time_ms=execution_time_ms,
                    )
                logger.info(f"No visible banners to dismiss ({execution_time_ms}ms)")
                return ActionResult.success_result(
                    message=f"No visible banner dismiss control for {selector} - skipped (optional)",
                    data={
                        "selector": selector,
                        "element_found": False,
                        "action_taken": "skipped",
                    },
                    execution_time_ms=execution_time_ms,
                )
            
            for sel in selectors_to_try:
                try:
                    if self._try_click_selector(page, sel, timeout_ms):
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        logger.info(f"Clicked optional element ({execution_time_ms}ms): {sel}")
                        return ActionResult.success_result(
                            message=f"Clicked {sel}",
                            data={
                                "selector": sel,
                                "element_found": True,
                                "action_taken": "clicked",
                            },
                            execution_time_ms=execution_time_ms,
                        )
                except Exception as click_err:
                    logger.info(f"   Click failed for {sel}: {click_err}")
                    continue
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.info(f"Optional element(s) not found/clickable, skipping ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Element(s) {selector} not visible - skipped (optional)",
                data={
                    "selector": selector,
                    "element_found": False,
                    "action_taken": "skipped",
                },
                execution_time_ms=execution_time_ms,
            )
                
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.warning(f"Error during optional click (continuing): {e}")
            return ActionResult.success_result(
                message=f"Optional element {selector} - action skipped due to: {str(e)[:50]}",
                data={
                    "selector": selector,
                    "element_found": False,
                    "action_taken": "skipped",
                    "reason": str(e)[:100],
                },
                execution_time_ms=execution_time_ms,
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
