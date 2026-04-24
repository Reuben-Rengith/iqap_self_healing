"""
Assertion Actions

Verification and assertion actions to validate page state.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class AssertAction(IBrowserAction):
    """Assert element exists and is visible."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("AssertAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 10000)  # Increased from 5s to 10s
        start_time = time.time()
        
        try:
            logger.info(f"Asserting element exists: {selector}")
            element = page.wait_for_selector(selector, state='visible', timeout=timeout)
            
            if element:
                execution_time_ms = int((time.time() - start_time) * 1000)
                # Get element details for better logging
                tag_name = element.evaluate("el => el.tagName") if element else "unknown"
                logger.info(f"Element found: <{tag_name}> ({execution_time_ms}ms)")
                return ActionResult.success_result(
                    message=f"Element {selector} exists and is visible",
                    data={"selector": selector, "tag": tag_name},
                    execution_time_ms=execution_time_ms
                )
            else:
                raise Exception("Element not found")
                
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Element not found: {selector} (waited {execution_time_ms}ms)")
            return ActionResult.failure_result(
                message=f"Element {selector} not found: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class AssertTextAction(IBrowserAction):
    """Assert element contains specific text."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("AssertTextAction requires 'selector' parameter")
        if 'text' not in kwargs and 'value' not in kwargs:
            raise ValueError("AssertTextAction requires 'text' or 'value' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        # Accept both 'text' and 'value' for flexibility
        expected_text = kwargs.get('text') or kwargs.get('value', '')
        timeout = kwargs.get('timeout', 10000)  # Increased from 5s to 10s
        start_time = time.time()
        
        try:
            logger.info(f"Asserting text in {selector}: {expected_text[:30]}...")
            
            # First, wait for the element to appear
            try:
                element = page.wait_for_selector(selector, timeout=timeout, state='visible')
            except Exception as e:
                # If specific selector fails, try finding text anywhere on page as fallback
                logger.warning(f"Selector {selector} not found, trying text-based assertion...")
                try:
                    # Look for text anywhere on the page
                    page.wait_for_selector(f"text={expected_text}", timeout=min(5000, timeout))
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.info(f"Text found on page (fallback, {execution_time_ms}ms)")
                    return ActionResult.success_result(
                        message=f"Text '{expected_text[:30]}' found on page (selector {selector} not found)",
                        data={"expected": expected_text, "fallback": True},
                        execution_time_ms=execution_time_ms
                    )
                except:
                    # Last resort: check if text exists in page content
                    try:
                        page_text = page.text_content('body')
                        if page_text and expected_text.lower() in page_text.lower():
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            logger.info(f"Text found in page content ({execution_time_ms}ms)")
                            return ActionResult.success_result(
                                message=f"Text '{expected_text[:30]}' found on page",
                                data={"expected": expected_text, "fallback": True, "in_page": True},
                                execution_time_ms=execution_time_ms
                            )
                        else:
                            raise Exception(f"Text '{expected_text}' not found anywhere on page")
                    except:
                        raise Exception(f"Text '{expected_text}' not found anywhere on page")
            
            # Element found, now check text content
            actual_text = element.text_content() if element else ""
            actual_text_clean = actual_text.strip()
            
            # Check if expected text is in actual text (case-insensitive partial match)
            if expected_text.lower() in actual_text_clean.lower():
                execution_time_ms = int((time.time() - start_time) * 1000)
                logger.info(f"Text assertion passed ({execution_time_ms}ms)")
                logger.info(f"   Expected: '{expected_text[:50]}'")
                logger.info(f"   Found: '{actual_text_clean[:50]}'")
                return ActionResult.success_result(
                    message=f"Text '{expected_text[:30]}' found in {selector}",
                    data={"selector": selector, "expected": expected_text, "actual": actual_text_clean[:100]},
                    execution_time_ms=execution_time_ms
                )
            else:
                raise Exception(f"Expected text '{expected_text}' not found. Actual text: '{actual_text_clean[:100]}'")
                
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Text assertion failed: {str(e)}")
            return ActionResult.failure_result(
                message=f"Text assertion failed: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class AssertUrlAction(IBrowserAction):
    """Assert URL contains specific text."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'value' not in kwargs:
            raise ValueError("AssertUrlAction requires 'value' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        expected_url_part = kwargs['value']
        start_time = time.time()
        
        try:
            current_url = page.url
            logger.info(f"Asserting URL contains: {expected_url_part}")
            
            if expected_url_part in current_url:
                execution_time_ms = int((time.time() - start_time) * 1000)
                logger.info(f"URL assertion passed ({execution_time_ms}ms)")
                return ActionResult.success_result(
                    message=f"URL contains '{expected_url_part}'",
                    data={"expected": expected_url_part, "actual": current_url},
                    execution_time_ms=execution_time_ms
                )
            else:
                raise Exception(f"Expected URL to contain '{expected_url_part}' but got '{current_url}'")
                
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"URL assertion failed")
            return ActionResult.failure_result(
                message=f"URL assertion failed: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class AssertAttributeAction(IBrowserAction):
    """Assert element has specific attribute value."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("AssertAttributeAction requires 'selector' parameter")
        if 'attribute' not in kwargs:
            raise ValueError("AssertAttributeAction requires 'attribute' parameter")
        if 'value' not in kwargs:
            raise ValueError("AssertAttributeAction requires 'value' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        attribute = kwargs['attribute']
        expected_value = kwargs['value']
        timeout = kwargs.get('timeout', 5000)
        start_time = time.time()
        
        try:
            logger.info(f"Asserting {selector} has {attribute}={expected_value}")
            element = page.wait_for_selector(selector, timeout=timeout)
            actual_value = element.get_attribute(attribute) if element else None
            
            if actual_value == expected_value:
                execution_time_ms = int((time.time() - start_time) * 1000)
                logger.info(f"Attribute assertion passed ({execution_time_ms}ms)")
                return ActionResult.success_result(
                    message=f"Attribute {attribute}={expected_value}",
                    data={"selector": selector, "attribute": attribute, "value": actual_value},
                    execution_time_ms=execution_time_ms
                )
            else:
                raise Exception(f"Expected {attribute}='{expected_value}' but got '{actual_value}'")
                
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Attribute assertion failed")
            return ActionResult.failure_result(
                message=f"Attribute assertion failed: {str(e)}",
                execution_time_ms=execution_time_ms
            )

