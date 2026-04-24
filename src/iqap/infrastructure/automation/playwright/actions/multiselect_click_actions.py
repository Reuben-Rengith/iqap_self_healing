"""
Multiselect Click Actions

Click actions for multiselect components: checkboxes and dropdowns.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class ClickMultiselectCheckboxAction(IBrowserAction):
    """
    Click action specifically for multiselect checkbox entries.
    
    Handles MUI checkbox structure and verifies the checkbox state changed:
    <div data-test-id="multi-select-entry-CH_MAT">
        <span class="MuiCheckbox-root">
            <input type="checkbox" data-test-id="multi-select-checkbox" value="CH_MAT">
        </span>
    </div>
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs and 'field_code' not in kwargs:
            raise ValueError("ClickMultiselectCheckboxAction requires 'selector' or 'field_code' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs.get('selector', '')
        field_code = kwargs.get('field_code', '')
        timeout = kwargs.get('timeout', 10000)
        start_time = time.time()
        
        try:
            # Build selector from field_code if provided
            if field_code and not selector:
                selector = f"[data-test-id='multi-select-entry-{field_code}'] .MuiCheckbox-root"
            
            logger.info(f"Clicking multiselect checkbox: {selector}")
            
            # Strategy 1: Try to find and click the MuiCheckbox-root span
            try:
                locator = page.locator(selector).first
                if locator.is_visible(timeout=3000):
                    # Get initial checkbox state
                    initial_checked = page.evaluate(f"""(selector) => {{
                        const entry = document.querySelector(selector.split(' .MuiCheckbox-root')[0]);
                        if (entry) {{
                            const checkbox = entry.querySelector('input[type="checkbox"]');
                            return checkbox ? checkbox.checked : null;
                        }}
                        return null;
                    }}""", selector)
                    
                    logger.info(f"   Initial checkbox state: {initial_checked}")
                    
                    # Click the checkbox
                    locator.click(timeout=timeout)
                    page.wait_for_timeout(300)  # Wait for state change
                    
                    # Verify state changed
                    final_checked = page.evaluate(f"""(selector) => {{
                        const entry = document.querySelector(selector.split(' .MuiCheckbox-root')[0]);
                        if (entry) {{
                            const checkbox = entry.querySelector('input[type="checkbox"]');
                            return checkbox ? checkbox.checked : null;
                        }}
                        return null;
                    }}""", selector)
                    
                    logger.info(f"   Final checkbox state: {final_checked}")
                    
                    if initial_checked != final_checked:
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        logger.info(f"Checkbox state changed: {initial_checked} → {final_checked} ({execution_time_ms}ms)")
                        return ActionResult.success_result(
                            message=f"Clicked checkbox and state changed from {initial_checked} to {final_checked}",
                            data={"selector": selector, "initial_state": initial_checked, "final_state": final_checked},
                            execution_time_ms=execution_time_ms
                        )
                    else:
                        logger.warning(f"   Checkbox state did NOT change, trying JavaScript click...")
            except Exception as e:
                logger.debug(f"   Standard click failed: {e}")
            
            # Strategy 2: JavaScript click with state verification
            result = page.evaluate(f"""(selector) => {{
                // Extract entry selector
                const entrySelector = selector.split(' .MuiCheckbox-root')[0];
                const entry = document.querySelector(entrySelector);
                
                if (!entry) {{
                    return {{ success: false, error: 'Entry not found: ' + entrySelector }};
                }}
                
                const checkbox = entry.querySelector('input[type="checkbox"]');
                const muiCheckbox = entry.querySelector('.MuiCheckbox-root');
                
                if (!checkbox) {{
                    return {{ success: false, error: 'Checkbox input not found' }};
                }}
                
                const initialState = checkbox.checked;
                
                // Try clicking the MUI checkbox span (triggers React handler)
                if (muiCheckbox) {{
                    muiCheckbox.click();
                }}
                
                // Wait a bit and check state
                return new Promise(resolve => {{
                    setTimeout(() => {{
                        const finalState = checkbox.checked;
                        if (initialState !== finalState) {{
                            resolve({{ success: true, initialState, finalState, method: 'mui_click' }});
                        }} else {{
                            // Try clicking the input directly
                            checkbox.click();
                            setTimeout(() => {{
                                const finalState2 = checkbox.checked;
                                if (initialState !== finalState2) {{
                                    resolve({{ success: true, initialState, finalState: finalState2, method: 'input_click' }});
                                }} else {{
                                    // Try dispatching change event
                                    checkbox.checked = !initialState;
                                    checkbox.dispatchEvent(new Event('change', {{ bubbles: true }}));
                                    setTimeout(() => {{
                                        const finalState3 = checkbox.checked;
                                        resolve({{ 
                                            success: initialState !== finalState3, 
                                            initialState, 
                                            finalState: finalState3, 
                                            method: 'forced_change' 
                                        }});
                                    }}, 100);
                                }}
                            }}, 100);
                        }}
                    }}, 100);
                }});
            }}""", selector)
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            if result and result.get('success'):
                logger.info(f"Checkbox clicked via {result.get('method')}: {result.get('initialState')} → {result.get('finalState')} ({execution_time_ms}ms)")
                return ActionResult.success_result(
                    message=f"Clicked checkbox via {result.get('method')}, state changed to {result.get('finalState')}",
                    data=result,
                    execution_time_ms=execution_time_ms
                )
            else:
                error_msg = result.get('error', 'Unknown error') if result else 'JavaScript returned null'
                logger.error(f"Failed to click checkbox: {error_msg}")
                return ActionResult.failure_result(
                    message=f"Failed to click checkbox: {error_msg}",
                    execution_time_ms=execution_time_ms
                )
                
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Checkbox click failed: {e}")
            return ActionResult.failure_result(
                message=f"Failed to click multiselect checkbox: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class ClickMultiselectDropdownAction(IBrowserAction):
    """
    Click action specifically for multiselect dropdown components.
    
    Handles the common DOM structure:
    <div class="multiselect-values">
        <span class="multiselect-values__label">Fields</span>
        <span data-test-id="multi-select-dropdown-button">...</span>
    </div>
    
    Use this action when you need to click a multiselect dropdown identified by its label.
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'label' not in kwargs and 'selector' not in kwargs:
            raise ValueError("ClickMultiselectDropdownAction requires 'label' or 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        label = kwargs.get('label', '')
        selector = kwargs.get('selector', '')
        timeout = kwargs.get('timeout', 10000)
        start_time = time.time()
        
        try:
            logger.info(f"Clicking multiselect dropdown: label='{label}', selector='{selector}'")
            
            # If a direct selector is provided, use it
            if selector:
                try:
                    page.click(selector, timeout=timeout)
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.info(f"Clicked multiselect dropdown via selector ({execution_time_ms}ms)")
                    return ActionResult.success_result(
                        message=f"Clicked multiselect dropdown: {selector}",
                        data={"selector": selector, "method": "direct_selector"},
                        execution_time_ms=execution_time_ms
                    )
                except Exception as selector_error:
                    logger.debug(f"   Direct selector failed: {selector_error}")
            
            if label:
                # Try multiple selector strategies for the multiselect dropdown
                selectors_to_try = [
                    # Strategy 1: Parent with :has() and child button (Playwright-specific)
                    f".multiselect-values:has(.multiselect-values__label:text('{label}')) [data-test-id='multi-select-dropdown-button']",
                    # Strategy 2: Sibling selector using JavaScript
                    None,  # Will use JS evaluation below
                    # Strategy 3: Find by text content and navigate to sibling
                    f"text='{label}' >> xpath=../following-sibling::span[@data-test-id='multi-select-dropdown-button']",
                    # Strategy 4: Generic data-test-id if only one dropdown visible
                    "[data-test-id='multi-select-dropdown-button']",
                ]
                
                for sel in selectors_to_try:
                    if sel is None:
                        # Use JavaScript to find and click the button
                        try:
                            clicked = page.evaluate(f"""(label) => {{
                                // Find the label span with the matching text
                                const labels = document.querySelectorAll('.multiselect-values__label');
                                for (const labelEl of labels) {{
                                    if (labelEl.textContent.trim() === label) {{
                                        // Found the label, now find the dropdown button in the same container
                                        const container = labelEl.closest('.multiselect-values');
                                        if (container) {{
                                            const button = container.querySelector('[data-test-id="multi-select-dropdown-button"]');
                                            if (button) {{
                                                button.click();
                                                return true;
                                            }}
                                        }}
                                    }}
                                }}
                                return false;
                            }}""", label)
                            
                            if clicked:
                                execution_time_ms = int((time.time() - start_time) * 1000)
                                logger.info(f"Clicked multiselect dropdown via JavaScript ({execution_time_ms}ms)")
                                return ActionResult.success_result(
                                    message=f"Clicked multiselect dropdown with label '{label}'",
                                    data={"label": label, "method": "javascript"},
                                    execution_time_ms=execution_time_ms
                                )
                        except Exception as js_error:
                            logger.debug(f"   JavaScript click failed: {js_error}")
                        continue
                    
                    try:
                        locator = page.locator(sel).first
                        if locator.is_visible(timeout=2000):
                            locator.click(timeout=timeout)
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            logger.info(f"Clicked multiselect dropdown via: {sel[:50]}... ({execution_time_ms}ms)")
                            return ActionResult.success_result(
                                message=f"Clicked multiselect dropdown with label '{label}'",
                                data={"label": label, "selector": sel, "method": "selector"},
                                execution_time_ms=execution_time_ms
                            )
                    except Exception as e:
                        logger.debug(f"   Selector '{sel[:50]}...' failed: {e}")
                        continue
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to find multiselect dropdown with label '{label}'",
                execution_time_ms=execution_time_ms
            )
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to click multiselect dropdown: {str(e)}",
                execution_time_ms=execution_time_ms
            )
