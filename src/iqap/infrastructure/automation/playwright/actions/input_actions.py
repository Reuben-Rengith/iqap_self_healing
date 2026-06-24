"""
Input Actions

Keyboard and text input actions: type, clear, press_key, key combinations.
"""
import re
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult
from ...gojs_clipboard import try_gojs_clipboard_via_keyboard


logger = logging.getLogger(__name__)


class TypeAction(IBrowserAction):
    """Type text into an element."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("TypeAction requires 'selector' parameter")
        if 'value' not in kwargs:
            raise ValueError("TypeAction requires 'value' parameter")
    
    def _is_dialog_visible(self, page: Page) -> bool:
        """Check if any dialog/modal is currently visible on the page."""
        try:
            # Common dialog selectors
            dialog_selectors = [
                '[role="dialog"]',
                '.MuiDialog-root',
                '.MuiDialog-paper',
                '.MuiModal-root',
                '[data-test-id*="dialog"]',
                '.modal.show',
                '.modal-dialog',
                '[aria-modal="true"]',
            ]
            
            for dialog_selector in dialog_selectors:
                try:
                    locator = page.locator(dialog_selector)
                    if locator.count() > 0 and locator.first.is_visible():
                        return True
                except Exception:
                    continue
            
            return False
        except Exception:
            return False
    
    def _find_element_in_visible_dialog(self, page: Page, selector: str) -> str:
        """
        If a dialog is visible, try to find the element inside the dialog.
        Returns a dialog-scoped selector if element is found inside dialog,
        otherwise returns the original selector.
        """
        try:
            # Dialog container selectors to try
            dialog_containers = [
                '.MuiDialog-paper',
                '.MuiDialog-root',
                '[role="dialog"]',
                '.MuiModal-root',
                '.modal-content',
                '[aria-modal="true"]',
            ]
            
            for container in dialog_containers:
                try:
                    container_locator = page.locator(container)
                    if container_locator.count() > 0 and container_locator.first.is_visible():
                        # Try to find element inside this dialog container
                        scoped_selector = f"{container} {selector}"
                        element_locator = page.locator(scoped_selector)
                        if element_locator.count() > 0:
                            logger.info(f"   Found element inside dialog container: {container}")
                            return scoped_selector
                except Exception:
                    continue
            
            # No element found in any dialog container, return original
            return selector
        except Exception:
            return selector
    
    def _is_handsontable_cell(self, element) -> bool:
        """Check if element is a Handsontable cell that needs special handling."""
        try:
            return element.evaluate("""el => {
                // Check if element is a td with col-name attribute (Handsontable cell)
                if (el.tagName.toLowerCase() === 'td' && el.hasAttribute('col-name')) {
                    return true;
                }
                // Check if element has hot-table or handsontable class
                if (el.classList.contains('hot-table') || el.classList.contains('handsontable')) {
                    return true;
                }
                // Check if parent table is Handsontable
                const table = el.closest('.handsontable, .hot-table');
                if (table) {
                    return true;
                }
                return false;
            }""")
        except Exception:
            return False

    def _is_code_editor_context(self, description: str = "", selector: str = "") -> bool:
        """Return True when the step clearly targets a code/query editor."""
        description_lower = str(description or "").lower()
        selector_lower = str(selector or "").lower()
        code_editor_keywords = [
            'monaco', 'codemirror', 'ace editor',
            'edit calculation',
            'enter calculation', 'type calculation', 'write formula',
            'enter formula', 'type formula', 'enter expression',
            'type expression', 'code editor', 'formula editor',
            'calculation editor', 'expression editor',
            'write query', 'enter query', 'type query',
            'query editor', 'sql editor', 'write sql query',
        ]
        return any(kw in description_lower for kw in code_editor_keywords) or any(
            kw in selector_lower for kw in [
                'monaco',
                'codemirror',
                'ace_',
                'code-editor',
                'formula-editor',
                'calculation-editor',
                'expression-editor',
            ]
        )

    def _is_code_editor_element(self, element: Any) -> bool:
        """Check whether the resolved element is a Monaco/CodeMirror/Ace/editor container."""
        try:
            return bool(element.evaluate("""el => {
                const editorSelector = [
                    '.monaco-editor',
                    '.monaco-scrollable-element.editor-scrollable',
                    '[class*="monaco"]',
                    '.CodeMirror',
                    '.cm-editor',
                    '[class*="codemirror"]',
                    '.ace_editor',
                    '[class*="ace-editor"]',
                    '.code-editor',
                    '.formula-editor',
                    '.calculation-editor',
                    '.expression-editor'
                ].join(', ');

                if (el.matches?.(editorSelector)) return true;
                if (el.closest?.(editorSelector)) return true;
                if (el.querySelector?.(editorSelector)) return true;

                const className = String(el.className || '').toLowerCase();
                return className.includes('monaco');
            }"""))
        except Exception:
            return False

    def _find_and_type_into_code_editor(self, page: Page, value: str, delay: int = 10) -> bool:
        """
        Find a code editor (Monaco, CodeMirror, Ace, or contenteditable) and type into it.
        
        This handles calculation editors, SQL editors, and other code editing panels
        that appear after clicking "Edit" buttons in applications.
        
        Args:
            page: Playwright Page instance
            value: Text to type
            delay: Delay between keystrokes in ms
            
        Returns:
            True if typing was successful, False otherwise
        """
        try:
            logger.info(f"   Looking for code editor (Monaco, CodeMirror, or contenteditable)...")
            
            # Detect a visible editor target and return concrete click coordinates.
            # Using DOM .click() inside evaluate() is not sufficient for Monaco focus.
            editor_result = page.evaluate("""() => {
                const isVisible = (el) => {
                    if (!el) return false;
                    const rect = el.getBoundingClientRect();
                    return rect.width > 0 && rect.height > 0;
                };

                const toPoint = (el) => {
                    const rect = el.getBoundingClientRect();
                    return {
                        x: Math.round(rect.left + Math.min(24, Math.max(8, rect.width / 2))),
                        y: Math.round(rect.top + Math.min(16, Math.max(8, rect.height / 2))),
                        width: Math.round(rect.width),
                        height: Math.round(rect.height),
                    };
                };

                // Strategy 1: Monaco Editor
                const monacoEditors = document.querySelectorAll('.monaco-editor, [class*="monaco"]');
                for (const editor of monacoEditors) {
                    const textarea = editor.querySelector('textarea.inputarea, textarea');
                    if (textarea && isVisible(editor)) {
                        console.log('[CodeEditor] Found Monaco editor textarea');
                        return { found: true, type: 'monaco', selector: 'monaco-textarea', clickTarget: toPoint(editor) };
                    }

                    // Monaco might expose the visible code area but keep the input textarea elsewhere.
                    const lines = editor.querySelector('.view-lines, .view-line');
                    if (lines && isVisible(lines)) {
                        console.log('[CodeEditor] Found Monaco view-lines');
                        return { found: true, type: 'monaco', selector: 'monaco-view-lines', clickTarget: toPoint(lines) };
                    }
                }
                
                // Strategy 2: CodeMirror
                const cmEditors = document.querySelectorAll('.CodeMirror, .cm-editor, [class*="codemirror"]');
                for (const editor of cmEditors) {
                    const textarea = editor.querySelector('textarea');
                    if (textarea && isVisible(editor)) {
                        console.log('[CodeEditor] Found CodeMirror textarea');
                        return { found: true, type: 'codemirror', selector: 'codemirror-textarea', clickTarget: toPoint(editor) };
                    }
                    const content = editor.querySelector('.cm-content, .CodeMirror-code');
                    if (content && isVisible(content)) {
                        console.log('[CodeEditor] Found CodeMirror content');
                        return { found: true, type: 'codemirror', selector: 'codemirror-content', clickTarget: toPoint(content) };
                    }
                }
                
                // Strategy 3: Ace Editor
                const aceEditors = document.querySelectorAll('.ace_editor, [class*="ace-editor"]');
                for (const editor of aceEditors) {
                    const textarea = editor.querySelector('textarea.ace_text-input');
                    if (textarea && isVisible(editor)) {
                        console.log('[CodeEditor] Found Ace editor textarea');
                        return { found: true, type: 'ace', selector: 'ace-textarea', clickTarget: toPoint(editor) };
                    }
                }
                
                // Strategy 4: Generic contenteditable divs (often used for rich text/code)
                const editables = document.querySelectorAll('[contenteditable="true"]');
                for (const editable of editables) {
                    const rect = editable.getBoundingClientRect();
                    // Only consider visible editables of reasonable size (not tiny ones)
                    if (rect.width > 100 && rect.height > 20 && rect.width > 0 && rect.height > 0) {
                        console.log('[CodeEditor] Found contenteditable element:', editable.className);
                        return { found: true, type: 'contenteditable', selector: 'contenteditable', clickTarget: toPoint(editable) };
                    }
                }
                
                // Strategy 5: Look for any textarea that might be a code editor
                const textareas = document.querySelectorAll('textarea');
                for (const textarea of textareas) {
                    const rect = textarea.getBoundingClientRect();
                    // Only consider visible textareas of reasonable size
                    if (rect.width > 100 && rect.height > 50 && rect.width > 0 && rect.height > 0) {
                        console.log('[CodeEditor] Found suitable textarea:', textarea.className);
                        return { found: true, type: 'textarea', selector: 'textarea', clickTarget: toPoint(textarea) };
                    }
                }
                
                // Strategy 6: Look for elements with editor-related classes
                const editorClasses = [
                    '.code-editor',
                    '.formula-editor',
                    '.calculation-editor',
                    '.expression-editor'
                ];
                for (const cls of editorClasses) {
                    const editors = document.querySelectorAll(cls);
                    for (const editor of editors) {
                        const rect = editor.getBoundingClientRect();
                        if (rect.width > 100 && rect.height > 20) {
                            // Try to find focusable child or focus the editor itself
                            const focusable = editor.querySelector('textarea, input, [contenteditable="true"]');
                            if (focusable) {
                                return { found: true, type: 'editor-class', selector: cls, clickTarget: toPoint(focusable) };
                            }
                            return { found: true, type: 'editor-class-click', selector: cls, clickTarget: toPoint(editor) };
                        }
                    }
                }
                
                return { found: false };
            }""")
            
            if editor_result and editor_result.get('found'):
                logger.info(f"   Found code editor: {editor_result.get('type')} ({editor_result.get('selector')})")

                click_target = editor_result.get("clickTarget") or {}
                click_x = click_target.get("x")
                click_y = click_target.get("y")
                if click_x is not None and click_y is not None:
                    page.mouse.click(click_x, click_y)
                    page.wait_for_timeout(100)

                if editor_result.get("type") == "monaco":
                    monaco_result = self._set_monaco_value_via_api(page, value)
                    if monaco_result.get("success"):
                        verification = self._verify_code_editor_content(page, value)
                        if verification.get("matched"):
                            logger.info(
                                f"   Successfully wrote Monaco editor content "
                                f"({monaco_result.get('method', 'monaco-api')})"
                            )
                            return True
                        logger.warning(
                            "   Monaco API reported success but verification still failed. "
                            f"Observed content preview: {verification.get('actual_preview', '')}"
                        )
                
                # Wait a moment for editor to be fully focused
                page.wait_for_timeout(200)
                
                # Clear any existing content first (select all and delete)
                try:
                    page.keyboard.press("Control+a")
                    page.wait_for_timeout(50)
                    page.keyboard.press("Delete")
                    page.wait_for_timeout(50)
                except Exception:
                    pass  # Some editors don't support select all
                
                # Type the value using keyboard
                logger.info(f"   Typing {len(value)} characters into code editor...")
                page.keyboard.type(value, delay=delay)
                page.wait_for_timeout(150)

                verification = self._verify_code_editor_content(page, value)
                if verification.get("matched"):
                    logger.info(
                        f"   Successfully typed into code editor "
                        f"({verification.get('matched_source', 'verified')})"
                    )
                    return True

                logger.warning(
                    "   Code editor verification failed after typing. "
                    f"Observed content preview: {verification.get('actual_preview', '')}"
                )
                return False
            else:
                logger.warning(f"   No code editor found on page")
                return False
                
        except Exception as e:
            logger.warning(f"   Code editor typing failed: {e}")
            return False

    def _set_monaco_value_via_api(self, page: Page, value: str) -> dict[str, Any]:
        """Try to update Monaco using its editor/model API when present."""
        try:
            result = page.evaluate(
                """(newValue) => {
                    const isVisible = (el) => {
                        if (!el) return false;
                        const rect = el.getBoundingClientRect();
                        return rect.width > 100 && rect.height > 20;
                    };

                    const monacoApi = window.monaco && window.monaco.editor;
                    if (!monacoApi) {
                        return { success: false, reason: 'monaco_api_unavailable' };
                    }

                    const visibleRoots = Array.from(document.querySelectorAll('.monaco-editor, [class*="monaco"]'))
                        .filter((el) => isVisible(el) && (el.classList.contains('monaco-editor') || el.querySelector('.view-lines, .view-line')));

                    const editorMatchesRoot = (editor, root) => {
                        try {
                            const domNode = editor.getDomNode && editor.getDomNode();
                            return !!domNode && (domNode === root || domNode.contains(root) || root.contains(domNode));
                        } catch {
                            return false;
                        }
                    };

                    let editors = [];
                    if (typeof monacoApi.getEditors === 'function') {
                        editors = monacoApi.getEditors();
                    }

                    for (const root of visibleRoots) {
                        for (const editor of editors) {
                            if (!editorMatchesRoot(editor, root)) continue;
                            try {
                                if (typeof editor.focus === 'function') editor.focus();
                                if (typeof editor.setValue === 'function') {
                                    editor.setValue(newValue);
                                    return { success: true, method: 'editor.setValue' };
                                }
                                const model = editor.getModel && editor.getModel();
                                if (model && typeof model.setValue === 'function') {
                                    model.setValue(newValue);
                                    return { success: true, method: 'model.setValue' };
                                }
                            } catch (err) {
                                return { success: false, reason: String(err) };
                            }
                        }
                    }

                    if (typeof monacoApi.getModels === 'function') {
                        const models = monacoApi.getModels();
                        if (models.length === 1 && typeof models[0].setValue === 'function') {
                            models[0].setValue(newValue);
                            return { success: true, method: 'single-model.setValue' };
                        }
                    }

                    return { success: false, reason: 'no_visible_monaco_editor_match' };
                }""",
                value,
            )
            return result or {"success": False, "reason": "empty_result"}
        except Exception as monaco_error:
            logger.debug(f"   Monaco API write failed: {monaco_error}")
            return {"success": False, "reason": str(monaco_error)}

    def _verify_code_editor_content(self, page: Page, expected_value: str) -> dict[str, Any]:
        """Verify the expected text is present in a visible code editor."""
        try:
            result = page.evaluate(
                """(expectedValue) => {
                    const normalize = (value) => String(value || '')
                        .replace(/\\r\\n/g, '\\n')
                        .replace(/\\s+/g, ' ')
                        .trim();

                    const expected = normalize(expectedValue);
                    const candidates = [];

                    const pushCandidate = (label, value) => {
                        if (value === undefined || value === null) return;
                        const text = String(value);
                        if (text.trim()) {
                            candidates.push({ label, value: text });
                        }
                    };

                    const monacoApi = window.monaco && window.monaco.editor;
                    if (monacoApi && typeof monacoApi.getModels === 'function') {
                        monacoApi.getModels().forEach((model, index) => {
                            try {
                                pushCandidate(`monaco-model-${index}`, model.getValue());
                            } catch {}
                        });
                    }

                    document.querySelectorAll('.monaco-editor, [class*="monaco"]').forEach((editor, index) => {
                        pushCandidate(`monaco-${index}-lines`, editor.querySelector('.view-lines, .view-line')?.textContent);
                        pushCandidate(`monaco-${index}-text`, editor.textContent);
                    });

                    document.querySelectorAll('.CodeMirror, .cm-editor, [class*="codemirror"]').forEach((editor, index) => {
                        pushCandidate(`codemirror-${index}-textarea`, editor.querySelector('textarea')?.value);
                        pushCandidate(`codemirror-${index}-content`, editor.querySelector('.cm-content, .CodeMirror-code')?.textContent);
                        pushCandidate(`codemirror-${index}-text`, editor.textContent);
                    });

                    document.querySelectorAll('.ace_editor, [class*="ace-editor"]').forEach((editor, index) => {
                        pushCandidate(`ace-${index}-textarea`, editor.querySelector('textarea.ace_text-input, textarea')?.value);
                        pushCandidate(`ace-${index}-text`, editor.textContent);
                    });

                    document.querySelectorAll('[contenteditable="true"]').forEach((editable, index) => {
                        const rect = editable.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            pushCandidate(`contenteditable-${index}`, editable.textContent || editable.innerText);
                        }
                    });

                    document.querySelectorAll('textarea').forEach((textarea, index) => {
                        const rect = textarea.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            pushCandidate(`textarea-${index}`, textarea.value);
                        }
                    });

                    const active = document.activeElement;
                    if (active) {
                        pushCandidate('active-value', active.value);
                        pushCandidate('active-text', active.textContent || active.innerText);
                    }

                    const matched = candidates.find((candidate) => {
                        const normalized = normalize(candidate.value);
                        return normalized === expected || normalized.includes(expected);
                    });

                    const preview = matched?.value || candidates[0]?.value || '';
                    return {
                        matched: Boolean(matched),
                        matched_source: matched?.label || null,
                        actual_preview: String(preview).slice(0, 200)
                    };
                }""",
                expected_value,
            )
            return result or {"matched": False, "matched_source": None, "actual_preview": ""}
        except Exception as verify_error:
            logger.debug(f"   Could not verify code editor content: {verify_error}")
            return {"matched": False, "matched_source": None, "actual_preview": ""}
    
    def _type_into_handsontable(self, page: Page, selector: str, value: str, delay: int = 50) -> bool:
        """
        Type into a Handsontable cell.
        
        Handsontable creates a dynamic editor (input/textarea) when a cell is clicked/activated.
        We need to use keyboard.type() to enter data, which Handsontable will capture.
        
        Returns True if typing was successful, False otherwise.
        """
        try:
            logger.info(f"   Detected Handsontable cell - using keyboard.type() method")
            
            # Click the cell first to ensure it's in edit mode
            # (The cell should already be clicked, but double-click activates edit mode for sure)
            page.click(selector)
            time.sleep(0.1)  # Small delay for Handsontable to process
            
            # Try double-click to activate edit mode (Handsontable often requires this)
            page.dblclick(selector)
            time.sleep(0.2)  # Wait for editor to appear
            
            # Now type using keyboard - Handsontable will capture this in its active editor
            page.keyboard.type(value, delay=delay)
            
            # Press Enter to confirm the value
            page.keyboard.press("Enter")
            time.sleep(0.1)  # Small delay for Handsontable to process
            
            logger.info(f"   Typed '{value}' into Handsontable cell via keyboard")
            return True
            
        except Exception as e:
            logger.warning(f"   Handsontable keyboard typing failed: {e}")
            return False
    
    def _auto_scroll_table_to_find_cell(self, page: Page, selector: str, max_attempts: int = 10) -> bool:
        """
        Auto-scroll a Handsontable/virtual table to find a cell that's not in the DOM.
        
        Virtual tables only render visible columns, so we need to scroll the table
        container horizontally to bring the target column into the rendered area.
        
        Args:
            page: Playwright page
            selector: The cell selector (should contain col-name or be a td selector)
            max_attempts: Maximum scroll attempts in each direction
            
        Returns:
            True if element was found after scrolling, False otherwise
        """
        try:
            # Common Handsontable scrollable container selectors
            table_containers = [
                '.handsontable .wtHolder',
                '.ht_master .wtHolder', 
                '.hot-table .wtHolder',
                '.handsontable .ht_master',
                '[class*="handsontable"] .wtHolder',
                'hot-table .wtHolder',
            ]
            
            # Find the scrollable container
            container_selector = None
            for container in table_containers:
                try:
                    if page.locator(container).first.is_visible():
                        container_selector = container
                        logger.debug(f"   Found table container: {container}")
                        break
                except:
                    continue
            
            if not container_selector:
                logger.debug(f"   No Handsontable container found")
                return False
            
            # Get the container's scroll width to know bounds
            scroll_info = page.evaluate(f"""
                (() => {{
                    const el = document.querySelector('{container_selector}');
                    if (!el) return null;
                    return {{
                        scrollLeft: el.scrollLeft,
                        scrollWidth: el.scrollWidth,
                        clientWidth: el.clientWidth
                    }};
                }})()
            """)
            
            if not scroll_info:
                return False
                
            logger.info(f"   Table scroll info: scrollLeft={scroll_info['scrollLeft']}, " +
                       f"scrollWidth={scroll_info['scrollWidth']}, clientWidth={scroll_info['clientWidth']}")
            
            # First, try scrolling to the left (reset position)
            page.evaluate(f"""
                (() => {{
                    const el = document.querySelector('{container_selector}');
                    if (el) el.scrollLeft = 0;
                }})()
            """)
            time.sleep(0.2)
            
            # Check if element exists now
            if page.locator(selector).count() > 0:
                logger.info(f"   Found element after scrolling to start")
                return True
            
            # Scroll right incrementally to find the element
            scroll_step = 300  # pixels per scroll
            max_scroll = scroll_info['scrollWidth'] - scroll_info['clientWidth']
            
            for i in range(max_attempts):
                current_scroll = min((i + 1) * scroll_step, max_scroll)
                
                page.evaluate(f"""
                    (() => {{
                        const el = document.querySelector('{container_selector}');
                        if (el) el.scrollLeft = {current_scroll};
                    }})()
                """)
                time.sleep(0.2)  # Wait for virtual rendering
                
                # Check if element exists now
                if page.locator(selector).count() > 0:
                    logger.info(f"   Found element after scrolling right to {current_scroll}px")
                    return True
                    
                if current_scroll >= max_scroll:
                    break
            
            logger.warning(f"   Could not find element after scrolling entire table width")
            return False
            
        except Exception as e:
            logger.debug(f"   Auto-scroll table failed: {e}")
            return False
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        
        description = (
            kwargs.get("description")
            or kwargs.get("_display_description")
            or kwargs.get("step_description")
            or ""
        )

        description_lower = str(description).lower()


        
        selector = kwargs['selector']
        value = kwargs['value']
        delay = kwargs.get('delay', 50)  # Typing delay in ms
        timeout = kwargs.get('timeout') or 30000
        verify_input = kwargs.get('verify_input', True)  # Verify input was entered
        strict_verify_input = kwargs.get('strict_verify_input', False)
        start_time = time.time()
        
        try:
            logger.info(f"Typing into {selector}: {value[:20]}...")
            
            # DIALOG SCOPING: When a dialog is visible, prefer elements inside the dialog
            # This prevents typing into elements behind the overlay (e.g., column headers)
            dialog_is_visible = self._is_dialog_visible(page)
            element_is_inside_dialog = False
            if dialog_is_visible:
                logger.info(f"   Dialog detected - checking for element inside dialog...")
                dialog_selector = self._find_element_in_visible_dialog(page, selector)
                if dialog_selector != selector:
                    logger.info(f"   Using dialog-scoped selector: {dialog_selector}")
                    selector = dialog_selector
                    element_is_inside_dialog = True
                else:
                    # Element NOT found inside dialog — try value-based AG-Grid row input
                    description = str(kwargs.get('description', '')).lower()
                    step_value = str(kwargs.get('value', '')).strip().upper()
                    # Only remap when an ag-grid input actually exists in the open dialog
                    if (
                        "field-input" in selector
                        and step_value
                        and re.fullmatch(r"[A-Z][A-Z0-9_]*", step_value)
                    ):
                        ag_grid_sel = (
                            f'[data-test-id="ag-grid-row-form-{step_value}"]'
                        )
                        dialog_ag_sel = self._find_element_in_visible_dialog(
                            page, ag_grid_sel
                        )
                        if dialog_ag_sel != ag_grid_sel:
                            logger.info(
                                f"   AG-GRID VALUE FIX: field-input → {dialog_ag_sel} "
                                f"(field code {step_value})"
                            )
                            selector = dialog_ag_sel
                            element_is_inside_dialog = True
                    # Inspector panel fields live outside MUI dialogs — keep global selector
                    if not element_is_inside_dialog:
                        if page.locator(selector).count() > 0:
                            logger.info(
                                f"   Using global selector (not inside dialog): {selector}"
                            )
                        else:
                            dialog_field_hints = [
                                'environment', 'version', 'description', 'id field',
                                'dialog', 'form', 'modal', 'popup', 'enter', 'input',
                            ]
                            if any(
                                hint in description for hint in dialog_field_hints
                            ):
                                error_msg = (
                                    f"VALIDATION FAILED: Element '{selector}' "
                                    f"not found inside the open dialog"
                                )
                                error_msg += (
                                    f"\n   Description suggests a dialog field: "
                                    f"'{kwargs.get('description', '')}'"
                                )
                                error_msg += (
                                    "\n   The dialog is open but the selector "
                                    "targets an element outside it"
                                )
                                logger.error(error_msg)
                                return ActionResult.failure_result(
                                    message=error_msg,
                                    execution_time_ms=int(
                                        (time.time() - start_time) * 1000
                                    ),
                                )
            
            # Pre-type: ensure element is scrolled into view first (like ClickAction does)
            # This is critical for elements in scrollable tables that may be out of the viewport
            try:
                locator = page.locator(selector).first
                # First wait for element to exist in DOM (attached state, not visible)
                locator.wait_for(state="attached", timeout=5000)
                # Scroll it into view - this handles horizontal scrolling in tables
                locator.scroll_into_view_if_needed()
                page.wait_for_timeout(100)  # Brief wait for scroll animations
                logger.debug(f"   Scrolled {selector} into view")
            except Exception as scroll_error:
                logger.debug(f"   Pre-type scroll preparation: {scroll_error}")
                # If element not found and it's a table cell selector, try auto-scrolling the table
                if "col-name=" in selector or "td[" in selector:
                    logger.info(f"   Element not found, attempting auto-scroll for table cell...")
                    if self._auto_scroll_table_to_find_cell(page, selector):
                        logger.info(f"   Found element after auto-scrolling table")
                    else:
                        logger.debug(f"   Could not find element after auto-scrolling")
            
            # Now wait for the element to be visible and enabled
            logger.debug(f"   Waiting for {selector} to be visible and enabled...")
            page.wait_for_selector(selector, state="visible", timeout=timeout)
            
            description_lower = str(kwargs.get('description', '')).lower()

            # Get element info for better error messages and validation
            element = page.query_selector(selector)
            if element:
                element_type = element.evaluate("el => el.tagName.toLowerCase()")
                input_type = element.evaluate("el => el.type || 'unknown'") if element_type == 'input' else 'unknown'
                aria_label = element.evaluate("el => el.getAttribute('aria-label') || ''")
                placeholder = element.evaluate("el => el.placeholder || ''")
                
                logger.debug(f"   Element details: <{element_type}> type='{input_type}' aria-label='{aria_label}' placeholder='{placeholder}'")
                
                # Reject non-typeable element types (checkbox, radio, button, etc.)
                non_typeable_types = {'checkbox', 'radio', 'button', 'submit', 'hidden', 'file', 'image', 'reset', 'range', 'color'}
                if element_type == 'input' and input_type in non_typeable_types:
                    error_msg = f"VALIDATION FAILED: Cannot type text into <input type='{input_type}'>"
                    error_msg += f"\n   Selector: {selector}"
                    error_msg += f"\n   Description: {kwargs.get('description', '')}"
                    error_msg += f"\n   This element is a '{input_type}', not a text input field"
                    logger.error(error_msg)
                    return ActionResult.failure_result(
                        message=error_msg,
                        execution_time_ms=int((time.time() - start_time) * 1000)
                    )
                
                # Check if this is a Handsontable cell - needs special handling
                if self._is_handsontable_cell(element):
                    if self._type_into_handsontable(page, selector, value, delay):
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        return ActionResult.success_result(
                            message=f"Typed into Handsontable cell {selector}",
                            data={"selector": selector, "value_length": len(value), "method": "handsontable_keyboard"},
                            execution_time_ms=execution_time_ms
                        )
                    else:
                        # Fall through to try standard fill method as backup
                        logger.info(f"   Trying standard fill method as fallback...")

                editor_targeted = self._is_code_editor_element(element) or self._is_code_editor_context(
                    kwargs.get('description', ''),
                    selector,
                )
                if editor_targeted:
                    logger.info("   Detected code editor target - using editor typing flow")
                    if self._find_and_type_into_code_editor(page, value, delay):
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        return ActionResult.success_result(
                            message=f"Typed into code editor {selector}",
                            data={"selector": selector, "value_length": len(value), "method": "editor_detection"},
                            execution_time_ms=execution_time_ms
                        )

                    execution_time_ms = int((time.time() - start_time) * 1000)
                    return ActionResult.failure_result(
                        message=f"VALIDATION FAILED: Could not write text into code editor for {selector}",
                        data={"selector": selector, "value_length": len(value)},
                        execution_time_ms=execution_time_ms
                    )
                
                # STRICT VALIDATION: Fail if typing into obviously wrong field
                # Check if typing password into non-password field
                if 'password' in description_lower and input_type != 'password':
                    error_msg = f"VALIDATION FAILED: Attempting to type password into non-password field (type='{input_type}')"
                    error_msg += f"\n   Selector: {selector}"
                    error_msg += f"\n   Field type: <{element_type}> type='{input_type}'"
                    error_msg += f"\n   Expected: input[type='password']"
                    logger.error(error_msg)
                    return ActionResult.failure_result(
                        message=error_msg,
                        execution_time_ms=int((time.time() - start_time) * 1000)
                    )
                
                # Check if typing email into wrong field (only check description, not value - passwords can contain @)
                if 'email' in description_lower:
                    # Email should go into input[type="email"] or at least have email/user in the label
                    if input_type == 'text' and aria_label:
                        # It's a text field - check if aria-label indicates it's for email
                        aria_lower = aria_label.lower()
                        if 'email' not in aria_lower and 'user' not in aria_lower and 'login' not in aria_lower:
                            error_msg = f"VALIDATION FAILED: Attempting to type email into unrelated field"
                            error_msg += f"\n   Selector: {selector}"
                            error_msg += f"\n   Field type: <{element_type}> type='{input_type}' aria-label='{aria_label}'"
                            error_msg += f"\n   Value being typed: {value}"
                            error_msg += f"\n   Expected: input[type='email'] or field with email/user in aria-label"
                            error_msg += f"\n   This field appears to be for: {aria_label}"
                            logger.error(error_msg)
                            return ActionResult.failure_result(
                                message=error_msg,
                                execution_time_ms=int((time.time() - start_time) * 1000)
                            )
                    elif input_type not in ['email', 'text']:
                        error_msg = f"VALIDATION FAILED: Attempting to type email into wrong field type"
                        error_msg += f"\n   Selector: {selector}"
                        error_msg += f"\n   Field type: <{element_type}> type='{input_type}'"
                        error_msg += f"\n   Expected: input[type='email'] or input[type='text']"
                        logger.error(error_msg)
                        return ActionResult.failure_result(
                            message=error_msg,
                            execution_time_ms=int((time.time() - start_time) * 1000)
                        )
            
            # FIX: When typing into an empty field inside a MUI dialog, use JavaScript
            # to set the value directly. This avoids a focus race condition where:
            # 1. MUI Menu close restores focus to the trigger button
            # 2. MUI Dialog opens and auto-focuses the first input
            # 3. The focus restoration causes a brief blur on the input
            # 4. MUI validation triggers "Required field" on the empty, blurred input
            # 5. The error persists even after focus returns to the field
            #
            # By using JS to set the value directly + dispatch React-compatible events,
            # we bypass this race condition entirely. The value is set atomically without
            # any intermediate empty states or focus/blur issues.
            current_value = ""
            if element:
                try:
                    current_value = element.evaluate("el => el.value") or ""
                except Exception:
                    pass
            
            if not current_value and element_is_inside_dialog:
                # Field is empty AND inside a dialog - use JavaScript to set value
                # directly to avoid MUI focus race condition validation errors
                logger.debug(f"   Dialog field is empty - using JS setValue to avoid validation race condition")
                try:
                    page.evaluate("""({selector, value}) => {
                        const el = document.querySelector(selector);
                        if (!el) return;
                        
                        // Clear any existing MUI validation errors caused by
                        // the Menu→Dialog focus race condition
                        const textField = el.closest('.MuiTextField-root') || el.closest('.MuiFormControl-root');
                        if (textField) {
                            textField.querySelectorAll('.Mui-error').forEach(e => e.classList.remove('Mui-error'));
                            const helperText = textField.querySelector('.MuiFormHelperText-root');
                            if (helperText && helperText.textContent.includes('Required')) {
                                helperText.style.display = 'none';
                            }
                        }
                        
                        // Focus the element
                        el.focus();
                        
                        // Use React's native input value setter to properly update
                        // React controlled inputs (standard DOM .value= won't trigger React onChange)
                        const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                            window.HTMLInputElement.prototype, 'value'
                        ).set;
                        nativeInputValueSetter.call(el, value);
                        
                        // Dispatch input and change events that React listens for
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                        el.dispatchEvent(new Event('change', { bubbles: true }));
                    }""", {"selector": selector, "value": value})
                    logger.debug(f"   Set value via JS successfully")
                except Exception as js_err:
                    # Fallback to standard fill if JS approach fails
                    logger.warning(f"   JS setValue failed ({js_err}), falling back to page.fill()")
                    page.fill(selector, value, timeout=timeout)
            elif not current_value:
                # Field is empty but NOT in a dialog - use type() for natural input
                logger.debug(f"   Field is empty - using type() to avoid triggering validation")
                page.click(selector, timeout=5000)
                page.type(selector, value, delay=delay)
            else:
                # Field has existing content - use fill() to clear and replace
                logger.debug(f"   Field has existing value '{current_value[:20]}...' - using fill() to replace")
                page.fill(selector, value, timeout=timeout)
            
            # Verify the input was actually entered (optional but recommended)
            if verify_input and element:
                try:
                    actual_value = element.evaluate("el => el.value")
                    normalized_actual = actual_value.strip() if isinstance(actual_value, str) else actual_value
                    normalized_expected = value.strip() if isinstance(value, str) else value
                    if normalized_actual != normalized_expected:
                        logger.warning(
                            f"WARNING: Expected value '{value}' but field contains '{actual_value}'"
                        )
                        logger.warning(
                            "   This might indicate the wrong field was targeted or value was cleared by JS"
                        )
                        if strict_verify_input:
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            failure_msg = (
                                f"VALIDATION FAILED: Input verification failed for {selector} - "
                                f"the expected text was not present after typing"
                            )
                            if isinstance(actual_value, str) and actual_value == "":
                                failure_msg = (
                                    f"VALIDATION FAILED: Input verification failed for {selector} - "
                                    "the field remained empty after typing"
                                )
                            logger.error(failure_msg)
                            return ActionResult.failure_result(
                                message=failure_msg,
                                data={
                                    "selector": selector,
                                    "expected_length": len(value) if isinstance(value, str) else None,
                                    "actual_length": len(actual_value) if isinstance(actual_value, str) else None,
                                },
                                execution_time_ms=execution_time_ms,
                            )
                except Exception as verify_error:
                    logger.debug(f"   Could not verify input value: {verify_error}")
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Typed successfully ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Typed into {selector}",
                data={"selector": selector, "value_length": len(value)},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            error_str = str(e)
            
            # Determine if this step is actually about typing into a code editor
            # Only allow code editor fallback when the context suggests it
            is_code_editor_context = self._is_code_editor_context(
                kwargs.get('description', ''),
                selector,
            )
            
            # FALLBACK 1: If fill() failed because element is not a standard input,
            # try to find and type into a code editor (Monaco, CodeMirror, etc.)
            # This is valid - element WAS found but isn't a regular input (likely a code editor)
            if "Element is not an <input>" in error_str or "not editable" in error_str.lower():
                logger.warning(f"   Standard fill failed - element not editable, trying code editor fallback...")
                if self._find_and_type_into_code_editor(page, value):
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    return ActionResult.success_result(
                        message=f"Typed into code editor (fallback from {selector})",
                        data={"selector": selector, "value_length": len(value), "method": "code_editor_keyboard"},
                        execution_time_ms=execution_time_ms
                    )
            
            # FALLBACK 2: If element not found, ONLY try code editor fallback when
            # the description suggests a code editor context (e.g., "edit calculation",
            # "enter formula", etc.). Do NOT blindly fall back to any editor on the page
            # for regular form fields - that would type into the wrong element.
            if "Timeout" in error_str or "not found" in error_str.lower() or "not visible" in error_str.lower():
                if is_code_editor_context:
                    logger.warning(f"   Element not found but description suggests code editor - trying code editor fallback...")
                    if self._find_and_type_into_code_editor(page, value):
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        return ActionResult.success_result(
                            message=f"Typed into code editor (fallback from {selector})",
                            data={"selector": selector, "value_length": len(value), "method": "code_editor_keyboard"},
                            execution_time_ms=execution_time_ms
                        )
                else:
                    #logger.warning(f"   Element '{selector}' not found - code editor fallback SKIPPED (description '{description_lower[:60]}...' does not indicate code editor context)")
                    logger.warning(
                        f"   Element '{selector}' not found - code editor fallback SKIPPED "
                        f"(description '{description_lower[:60]}...' does not indicate code editor context)"
                    )
            execution_time_ms = int((time.time() - start_time) * 1000)
            error_msg = f"Failed to type into {selector}: {error_str}"
            
            # Add helpful debugging info
            if "Timeout" in error_str:
                error_msg += f"\nHint: Element '{selector}' not found or not visible. Check if:"
                error_msg += f"\n   1. The selector is correct (try inspecting the page)"
                error_msg += f"\n   2. The element is hidden and needs a button click to reveal"
                error_msg += f"\n   3. The page navigation succeeded before this step"
            
            logger.error(error_msg)
            return ActionResult.failure_result(
                message=error_msg,
                execution_time_ms=execution_time_ms
            )


class ClearAction(IBrowserAction):
    """Clear an input field."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("ClearAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout') or 30000
        start_time = time.time()
        
        try:
            logger.info(f"Clearing field: {selector}")
            
            # First, wait for the element to be visible
            logger.debug(f"   Waiting for {selector} to be visible...")
            page.wait_for_selector(selector, state="visible", timeout=timeout)
            
            # Then clear it
            page.fill(selector, "", timeout=timeout)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Cleared successfully ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Cleared {selector}",
                data={"selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            error_msg = f"Failed to clear {selector}: {str(e)}"
            
            # Add helpful debugging info
            if "Timeout" in str(e):
                error_msg += f"\nHint: Element '{selector}' not found or not visible. Check the selector and page state."
            
            logger.error(error_msg)
            return ActionResult.failure_result(
                message=error_msg,
                execution_time_ms=execution_time_ms
            )


class PressKeyAction(IBrowserAction):
    """Press a keyboard key."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'key' not in kwargs and 'value' not in kwargs:
            raise ValueError("PressKeyAction requires 'key' or 'value' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        key = kwargs.get('key') or kwargs.get('value')
        selector = kwargs.get('selector')  # Optional: focus element first
        start_time = time.time()
        
        try:
            logger.info(f"Pressing key: {key}")
            
            if selector:
                page.focus(selector)
            
            page.keyboard.press(key)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Key pressed successfully ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Pressed key {key}",
                data={"key": key, "selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to press key {key}: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class PressKeyComboAction(IBrowserAction):
    """Press a key combination (e.g., Ctrl+A, Shift+Tab)."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'keys' not in kwargs and 'value' not in kwargs:
            raise ValueError("PressKeyComboAction requires 'keys' or 'value' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        keys = kwargs.get('keys') or kwargs.get('value')  # e.g., "Control+A"
        selector = kwargs.get('selector')
        start_time = time.time()
        
        try:
            logger.info(f"Pressing key combination: {keys}")

            gojs_result = try_gojs_clipboard_via_keyboard(page, keys, selector=selector)
            if gojs_result is not None:
                execution_time_ms = int((time.time() - start_time) * 1000)
                if gojs_result.get("success"):
                    operation = gojs_result.get("operation", "clipboard")
                    gojs_data = gojs_result.get("gojs") or {}
                    logger.info(
                        "GoJS %s via API (%sms, diagram=%s)",
                        operation,
                        execution_time_ms,
                        gojs_data.get("diagram"),
                    )
                    return ActionResult.success_result(
                        message=f"GoJS {operation} via API ({keys})",
                        data=gojs_result,
                        execution_time_ms=execution_time_ms,
                    )
                return ActionResult.failure_result(
                    message=gojs_result.get("message") or f"GoJS {gojs_result.get('operation')} failed",
                    data=gojs_result,
                    execution_time_ms=execution_time_ms,
                )
            
            if selector:
                page.focus(selector)
            
            page.keyboard.press(keys)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Key combo pressed successfully ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Pressed key combination {keys}",
                data={"keys": keys, "selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to press key combination {keys}: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class PasteAction(IBrowserAction):
    """Paste from clipboard (Ctrl+V) - optionally into a specific element."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # No required parameters - selector is optional
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        selector = kwargs.get('selector')  # Optional: focus element first
        start_time = time.time()
        
        try:
            if selector:
                logger.info(f"Pasting (Ctrl+V) into: {selector}")
                try:
                    page.locator(selector).first.wait_for(state='visible', timeout=10000)
                    page.focus(selector)
                except Exception as focus_error:
                    logger.debug(f"   Could not focus {selector}: {focus_error}")
            else:
                logger.info(f"Pasting (Ctrl+V)")

            gojs_result = try_gojs_clipboard_via_keyboard(page, "Control+V", selector=selector)
            if gojs_result is not None:
                execution_time_ms = int((time.time() - start_time) * 1000)
                if gojs_result.get("success"):
                    return ActionResult.success_result(
                        message="GoJS paste via API",
                        data=gojs_result,
                        execution_time_ms=execution_time_ms,
                    )
                return ActionResult.failure_result(
                    message=gojs_result.get("message") or "GoJS paste failed",
                    data=gojs_result,
                    execution_time_ms=execution_time_ms,
                )
            
            page.keyboard.press("Control+v")
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.info(f"Paste completed ({execution_time_ms}ms)")
            
            return ActionResult.success_result(
                message=f"Pasted from clipboard" + (f" into {selector}" if selector else ""),
                data={"selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to paste: {str(e)}",
                execution_time_ms=execution_time_ms
            )

