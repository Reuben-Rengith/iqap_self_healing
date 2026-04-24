"""
Scroll and Data Extraction Actions

Scrolling and data extraction operations.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


# =============================================================================
# SCROLL ACTIONS
# =============================================================================

class ScrollAction(IBrowserAction):
    """Scroll to element."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("ScrollAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Scrolling to: {selector}")
            element = page.wait_for_selector(selector, timeout=timeout)
            element.scroll_into_view_if_needed()
            time.sleep(0.3)  # Wait for scroll to complete
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Scrolled to element ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Scrolled to {selector}",
                data={"selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to scroll: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class ScrollByAction(IBrowserAction):
    """Scroll by specific amount."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # x and y are optional (defaults to 0)
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        x = kwargs.get('x', 0)
        y = kwargs.get('y', 500)  # Default scroll down
        start_time = time.time()
        
        try:
            logger.info(f"Scrolling by x={x}, y={y}")
            page.evaluate(f"window.scrollBy({x}, {y})")
            time.sleep(0.3)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Scrolled ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Scrolled by x={x}, y={y}",
                data={"x": x, "y": y},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to scroll: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class ScrollElementByAction(IBrowserAction):
    """
    Scroll a specific element container by x and y amounts.
    
    Useful for scrolling within virtual/lazy-rendered tables (like Handsontable)
    where columns are only rendered when the container is scrolled to them.
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("ScrollElementByAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        selector = kwargs['selector']
        x = kwargs.get('x', 0)
        y = kwargs.get('y', 0)
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Scrolling element {selector} by x={x}, y={y}")
            
            # Wait for the container element to exist
            element = page.wait_for_selector(selector, timeout=timeout)
            
            # Scroll the element using JavaScript
            page.evaluate("""
                (args) => {
                    const el = document.querySelector(args.selector);
                    if (el) {
                        el.scrollLeft += args.x;
                        el.scrollTop += args.y;
                    }
                }
            """, {"selector": selector, "x": x, "y": y})
            
            time.sleep(0.3)  # Wait for scroll and any lazy-rendering to complete
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Scrolled element by x={x}, y={y} ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Scrolled element {selector} by x={x}, y={y}",
                data={"selector": selector, "x": x, "y": y},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to scroll element: {str(e)}",
                execution_time_ms=execution_time_ms
            )


# =============================================================================
# DATA EXTRACTION ACTIONS
# =============================================================================

class GetTextAction(IBrowserAction):
    """Extract text from element."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("GetTextAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Extracting text from: {selector}")
            element = page.wait_for_selector(selector, timeout=timeout)
            text = element.text_content() if element else ""
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Text extracted: {text[:50]}... ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Extracted text from {selector}",
                data={"selector": selector, "text": text},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to extract text: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class GetAttributeAction(IBrowserAction):
    """Extract attribute value from element."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("GetAttributeAction requires 'selector' parameter")
        if 'attribute' not in kwargs:
            raise ValueError("GetAttributeAction requires 'attribute' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        attribute = kwargs['attribute']
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Extracting {attribute} from: {selector}")
            element = page.wait_for_selector(selector, timeout=timeout)
            value = element.get_attribute(attribute) if element else None
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Attribute extracted: {value} ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Extracted {attribute} from {selector}",
                data={"selector": selector, "attribute": attribute, "value": value},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to extract attribute: {str(e)}",
                execution_time_ms=execution_time_ms
            )

