"""
Test Execution Validators

Helper functions for validating test execution results.
"""
import asyncio
import logging
from typing import Dict, Any


logger = logging.getLogger(__name__)


def is_healable_error(error_message: str) -> bool:
    """
    Check if an error is potentially fixable through self-healing.
    
    Args:
        error_message: The error message to check
        
    Returns:
        True if error is healable (element not found, timeout, etc.)
    """
    
    healable_patterns = [
        "element not found",
        "not found",
        "locator",
        "timeout",
        "timed out",
        "waiting for selector",
        "waiting for locator",
        "not visible",
        "is not visible",
        "cannot click",
        "click would not work",
        "element not found during scroll preparation",
        "strict mode violation",
        "element is detached",
        "detached",
        "selector",
        "unable to locate",
        "no node found",
    ]


    
    error_lower = error_message.lower()
    return any(pattern in error_lower for pattern in healable_patterns)


def is_form_submit_action(action: str, selector: str, description: str) -> bool:
    """
    Detect if the action is a form submission click.
    
    Args:
        action: The action type (click, type, etc.)
        selector: The element selector
        description: Step description
        
    Returns:
        True if this appears to be a form submission
    """
    if action != "click":
        return False
    
    selector_lower = (selector or "").lower()
    description_lower = (description or "").lower()
    
    # EXCLUDE patterns - these are NOT form submissions
    # Dropdown toggles, menu buttons, expand buttons should not trigger form validation
    exclude_patterns = [
        "dropdown", "menu", "toggle", "expand", "collapse",
        "accordion", "tab", "nav", "navigation",
    ]
    
    # If selector or description contains exclude patterns, this is NOT a form submit
    if any(p in selector_lower for p in exclude_patterns):
        return False
    if any(p in description_lower for p in exclude_patterns):
        return False
    
    # Check selector for submit patterns
    submit_selector_patterns = [
        "submit-btn", "submit_btn", "submitbtn",
        "add-btn", "add_btn", "addbtn",
        "save-btn", "save_btn", "savebtn",
        "confirm-btn", "confirm_btn", "confirmbtn",
        "ok-btn", "ok_btn", "okbtn",
        "create-btn", "create_btn", "createbtn",
        "type=\"submit\"", "type='submit'",
    ]
    
    # Check description for submit patterns - be more specific to avoid false positives
    submit_description_patterns = [
        "submit form", "submit the form",
        "click add button", "click submit", "click save",
        "save form", "confirm dialog", "submit dialog",
        "add to cart", "place order", "complete purchase",
    ]
    
    selector_match = any(p in selector_lower for p in submit_selector_patterns)
    description_match = any(p in description_lower for p in submit_description_patterns)
    
    return selector_match or description_match


def _validate_form_submission_sync(page, selector: str, logger) -> dict:
    """
    Synchronous form submission validation (runs in Playwright's executor thread).
    
    Checks if a dialog is still visible after a form submit click,
    which would indicate the submission failed (e.g. validation errors).
    
    Args:
        page: Playwright Page instance
        selector: The selector that was clicked
        logger: Logger instance
        
    Returns:
        dict with validation result: {"valid": bool, "warning": str or None}
    """
    import time
    try:
        if not page:
            return {"valid": True, "warning": None}
        
        # Check for common dialog/modal selectors
        dialog_selectors = [
            "[role='dialog']",
            ".MuiDialog-root",
            ".modal",
            "[data-test-id*='dialog']",
            ".MuiPaper-root.MuiDialog-paper",
        ]
        
        # Poll for the dialog to close over several seconds.
        # Form submissions often trigger API calls that take time to complete,
        # so the dialog may remain open briefly while the request is in-flight.
        max_wait_seconds = 6
        poll_interval = 0.5
        elapsed = 0.0
        dialog_still_open = False
        dialog_found_selector = None
        
        while elapsed < max_wait_seconds:
            time.sleep(poll_interval)
            elapsed += poll_interval
            
            dialog_still_open = False
            dialog_found_selector = None
            
            for dialog_sel in dialog_selectors:
                try:
                    is_visible = page.evaluate("""(sel) => {
                        const el = document.querySelector(sel);
                        if (!el) return false;
                        const rect = el.getBoundingClientRect();
                        const style = window.getComputedStyle(el);
                        return rect.width > 0 && rect.height > 0 && 
                               style.display !== 'none' && 
                               style.visibility !== 'hidden';
                    }""", dialog_sel)
                    if is_visible:
                        dialog_still_open = True
                        dialog_found_selector = dialog_sel
                        break
                except Exception as e:
                    logger.debug(f"   Dialog check error for {dialog_sel}: {e}")
                    continue
            
            if not dialog_still_open:
                logger.info(f"   Dialog closed after {elapsed:.1f}s - form submission succeeded")
                return {"valid": True, "warning": None}
            
            logger.debug(f"   Dialog still open after {elapsed:.1f}s, waiting...")
        
        logger.warning(f"   Dialog still open after {max_wait_seconds}s: {dialog_found_selector}")
        
        if dialog_still_open:
            logger.warning(f"Dialog still visible after form submit click: {dialog_found_selector}")
            
            # Check for error messages using JavaScript
            error_info = page.evaluate("""() => {
                const errorSelectors = [
                    '.Mui-error',
                    '[class*="error"]',
                    '.error-message',
                    '.validation-error',
                    '[data-test-id*="error"]'
                ];
                
                for (const sel of errorSelectors) {
                    const el = document.querySelector(sel);
                    if (el) {
                        const rect = el.getBoundingClientRect();
                        const style = window.getComputedStyle(el);
                        const isVisible = rect.width > 0 && rect.height > 0 && 
                                         style.display !== 'none' && 
                                         style.visibility !== 'hidden';
                        if (isVisible) {
                            return {
                                hasError: true,
                                text: el.textContent?.trim()?.substring(0, 100) || 'Unknown error'
                            };
                        }
                    }
                }
                return { hasError: false, text: '' };
            }""")
            
            if error_info.get("hasError"):
                return {
                    "valid": False,
                    "warning": f"Form may not have submitted - dialog still open with validation errors: {error_info.get('text', 'Unknown error')}"
                }
            else:
                return {
                    "valid": False,
                    "warning": "Form may not have submitted - dialog is still visible. Check if required fields are filled or if the Add button was actually clicked."
                }
        
        return {"valid": True, "warning": None}
        
    except Exception as e:
        logger.debug(f"Form validation check error (non-critical): {e}")
        return {"valid": True, "warning": None}  # Don't fail on validation errors


async def validate_form_submission(driver, selector: str, logger) -> dict:
    """
    Validate if a form submission actually worked by checking for dialogs/errors.
    
    Runs the Playwright sync API calls in the driver's executor thread to avoid
    'Non-thread-safe operation' errors when calling from the async event loop.
    
    Args:
        driver: PlaywrightDriver instance
        selector: The selector that was clicked
        logger: Logger instance
        
    Returns:
        dict with validation result: {"valid": bool, "warning": str or None}
    """
    page = driver.page
    if not page:
        return {"valid": True, "warning": None}
    
    # Run Playwright sync calls in the driver's executor thread (same thread
    # where Playwright was initialized) to avoid cross-thread event loop errors.
    executor = getattr(driver, 'executor', None)
    if executor:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            executor,
            _validate_form_submission_sync,
            page, selector, logger
        )
    else:
        # Fallback: if no executor available, skip validation rather than crash
        logger.debug("No executor available for form validation, skipping")
        return {"valid": True, "warning": None}


def is_toggle_expand_click(action: str, selector: str, description: str) -> dict:
    """
    Detect if this click is for a toggle/expand button that should reveal elements.
    
    IMPORTANT: This should NOT match descriptions like "in the expanded window" or
    "inside expanded group" - those describe clicking elements INSIDE an already-expanded
    area, NOT clicking a toggle/expand button itself.
    
    Args:
        action: The action type (click, etc.)
        selector: The element selector
        description: Step description
        
    Returns:
        dict with toggle info: {"is_toggle": bool, "expected_elements": list}
    """
    if action != "click":
        return {"is_toggle": False, "expected_elements": []}
    
    selector_lower = (selector or "").lower()
    description_lower = (description or "").lower()
    
    # FIX: Detect descriptions that mention "expanded" as context (element is INSIDE 
    # something already expanded) - these are NOT toggle clicks.
    # Examples: "Click 'Signature' in the expanded window", "inside expanded group"
    expanded_context_phrases = [
        'in the expanded', 'inside expanded', 'inside the expanded',
        'within expanded', 'within the expanded', 'expanded window',
        'expanded group', 'expanded node', 'expanded panel'
    ]
    is_inside_expanded_context = any(phrase in description_lower for phrase in expanded_context_phrases)
    
    # If the description says the element is INSIDE something expanded, this is NOT a toggle click
    if is_inside_expanded_context:
        return {"is_toggle": False, "expected_elements": []}

    inspector_toggle_tokens = (
        "expand-btn",
        "toggle-btn",
        "inspector-expand-button",
        "expand_button",
        "toggle_button",
    )
    dropdown_field_tokens = ("dropdown", "drop down", "drop-down")
    inspector_panel_phrases = (
        "inspector expand",
        "expand inspector",
        "expand the inspector",
        "expand the panel",
        "expand panel",
        "inspector panel button",
        "inspector expander",
    )
    if any(token in selector_lower for token in inspector_toggle_tokens):
        if any(token in description_lower for token in dropdown_field_tokens):
            if not any(phrase in description_lower for phrase in inspector_panel_phrases):
                return {"is_toggle": False, "expected_elements": []}
    
    # Inspector/Details panel toggle patterns
    toggle_patterns = [
        # Inspector expand button - should reveal field-input and inspector-description-input
        {
            "selector_keywords": ["toggle-btn", "toggle_btn", "togglebtn", "expand-btn", "expand_btn", "expand-button", "expand_button"],
            "description_keywords": ["toggle button", "expand button", "inspector expand", "expand inspector", "expand the inspector", "expand the panel", "expand panel"],
            "expected_elements": [
                "[data-test-id='field-input']",
                "[data-test-id='inspector-description-input']"
            ]
        },
        # Accordion expand
        {
            "selector_keywords": ["accordion", "collapse-btn", "expand-icon"],
            "description_keywords": ["accordion", "collapse button", "expand section"],
            "expected_elements": []  # Generic, will just check if something appeared
        },
        # Dropdown/Menu toggle
        {
            "selector_keywords": ["dropdown-toggle", "menu-toggle"],
            "description_keywords": ["open dropdown", "open menu", "toggle menu", "toggle dropdown"],
            "expected_elements": []
        }
    ]
    
    for pattern in toggle_patterns:
        # Check selector match - selector keywords are more reliable indicators
        selector_match = any(kw in selector_lower for kw in pattern["selector_keywords"])
        # Check description match - use more specific phrases to avoid false positives
        description_match = any(kw in description_lower for kw in pattern["description_keywords"])
        
        if selector_match or description_match:
            return {
                "is_toggle": True,
                "expected_elements": pattern["expected_elements"],
                "pattern_name": pattern.get("description_keywords", ["toggle"])[0]
            }
    
    return {"is_toggle": False, "expected_elements": []}


def _validate_toggle_click_sync(page, selector: str, expected_elements: list, logger) -> dict:
    """
    Synchronous toggle click validation (runs in Playwright's executor thread).
    
    Checks if expected elements are visible after a toggle/expand click.
    
    Args:
        page: Playwright Page instance
        selector: The selector that was clicked
        expected_elements: List of selectors that should be visible after toggle
        logger: Logger instance
        
    Returns:
        dict with validation result: {"valid": bool, "warning": str or None}
    """
    import time
    try:
        # Wait for animation/transition to complete
        time.sleep(1.0)  # Give time for panel to expand
        
        if not page:
            return {"valid": True, "warning": None}
        
        if not expected_elements:
            # No specific elements to check, assume success
            return {"valid": True, "warning": None}
        
        # Check if expected elements are now visible using JavaScript
        visible_count = 0
        missing_elements = []
        
        for element_sel in expected_elements:
            try:
                is_visible = page.evaluate(f"""() => {{
                    const el = document.querySelector('{element_sel}');
                    if (!el) return false;
                    const rect = el.getBoundingClientRect();
                    const style = window.getComputedStyle(el);
                    return rect.width > 0 && rect.height > 0 && 
                           style.display !== 'none' && 
                           style.visibility !== 'hidden';
                }}""")
                if is_visible:
                    visible_count += 1
                    logger.debug(f"   Expected element visible: {element_sel}")
                else:
                    missing_elements.append(element_sel)
                    logger.debug(f"   Expected element NOT visible: {element_sel}")
            except Exception as check_error:
                missing_elements.append(element_sel)
                logger.debug(f"   Error checking element {element_sel}: {check_error}")
        
        # If none of the expected elements are visible, the toggle might not have worked
        # BUT don't fail the test - this is just a warning. The actual typing steps will fail
        # if the panel didn't expand, giving a more accurate error message.
        # This avoids false failures due to:
        # 1. Different selector names on actual page vs expected
        # 2. Panel already being expanded (so elements were already visible)
        # 3. Elements being dynamically loaded after our check
        if visible_count == 0 and len(expected_elements) > 0:
            logger.warning(f"Toggle validation: Expected elements not found - {', '.join(missing_elements[:3])}")
            logger.warning(f"   This may be OK if the page uses different selectors or panel was already expanded")
            return {
                "valid": True,  # Don't fail - let subsequent steps determine if toggle worked
                "warning": f"Toggle/expand click completed but expected elements not visible. Missing: {', '.join(missing_elements[:3])}. The panel may already be expanded or use different selectors."
            }
        
        # If some but not all elements visible, warn but don't fail
        if missing_elements and visible_count > 0:
            logger.warning(f"Some expected elements not visible after toggle: {missing_elements}")
        
        return {"valid": True, "warning": None}
        
    except Exception as e:
        logger.debug(f"Toggle validation check error (non-critical): {e}")
        return {"valid": True, "warning": None}  # Don't fail on validation errors


async def validate_toggle_click(driver, selector: str, expected_elements: list, logger) -> dict:
    """
    Validate if a toggle/expand click actually revealed the expected elements.
    
    Runs the Playwright sync API calls in the driver's executor thread to avoid
    'Non-thread-safe operation' errors when calling from the async event loop.
    
    Args:
        driver: PlaywrightDriver instance
        selector: The selector that was clicked
        expected_elements: List of selectors that should be visible after toggle
        logger: Logger instance
        
    Returns:
        dict with validation result: {"valid": bool, "warning": str or None}
    """
    page = driver.page
    if not page:
        return {"valid": True, "warning": None}
    
    if not expected_elements:
        return {"valid": True, "warning": None}
    
    # Run Playwright sync calls in the driver's executor thread (same thread
    # where Playwright was initialized) to avoid cross-thread event loop errors.
    executor = getattr(driver, 'executor', None)
    if executor:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            executor,
            _validate_toggle_click_sync,
            page, selector, expected_elements, logger
        )
    else:
        # Fallback: if no executor available, skip validation rather than crash
        logger.debug("No executor available for toggle validation, skipping")
        return {"valid": True, "warning": None}


__all__ = [
    "is_healable_error",
    "is_form_submit_action",
    "validate_form_submission",
    "_validate_form_submission_sync",
    "is_toggle_expand_click",
    "validate_toggle_click",
    "_validate_toggle_click_sync",
]
