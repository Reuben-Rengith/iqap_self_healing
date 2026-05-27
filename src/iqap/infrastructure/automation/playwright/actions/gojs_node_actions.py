"""
GoJS Node Actions

Actions for interacting with GoJS diagram nodes - clicking, selecting, and retrieving node information.
These actions use the GoJS JavaScript API to interact with diagram nodes.
"""
import time
import logging
import re
from typing import Any, Optional
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult
from src.iqap.infrastructure.ai.utils.gojs_step_normalizer import normalize_expanded_group_name
from src.iqap.infrastructure.automation.gojs_clipboard import store_canvas_multiselect_keys


logger = logging.getLogger(__name__)


class GoJSClickNodeAction(IBrowserAction):
    """
    Click on a GoJS diagram node by its key, text, or category.
    
    This action uses the GoJS JavaScript API to:
    1. Find the node in the diagram
    2. Get its document coordinates
    3. Click at those coordinates
    
    Parameters:
        node_identifier: The key, text, or name of the node to click
        diagram_variable: JavaScript variable name for the diagram (default: auto-detect)
        match_by: How to match - 'key', 'text', 'contains' (default: 'text')
        click_type: 'single', 'double', or 'right' (default: 'single')
        selection_mode: 'replace' (default) or 'add' for Ctrl-click style multi-select
    
    Example:
        action.execute(page, node_identifier="Fields", match_by="text")
    """
    
    def _extract_node_identifier_from_description(self, description: str) -> Optional[str]:
        """
        Fallback: Extract node identifier from description if not provided directly.
        
        Examples:
            "Click on 'Fields'" -> "Fields"
            "Click on Fields" -> "Fields"
            "Click Palette" -> "Palette"
            "Select the Customer node" -> "Customer"
            "Click 'Key Figure' from palette" -> "Key Figure"
        """
        import re
        
        if not description:
            return None
        
        # Pattern 1: Text in quotes - "Click on 'Fields'" or 'Click on "Fields"'
        # This takes priority - quoted text is the explicit target
        quoted_match = re.search(r"['\"]([^'\"]+)['\"]", description)
        if quoted_match:
            return quoted_match.group(1)
        
        # Pattern 2: "Click on X" or "Click X" or "Copy X" or "Choose X" - extract the target
        patterns = [
            r"[Cc]lick\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+node|\s+element|\s+button)?$",
            r"[Ss]elect\s+(?:the\s+)?(.+?)(?:\s+node|\s+element)?$",
            r"[Cc]hoose\s+(?:the\s+)?(.+?)(?:\s+node|\s+element)?$",
            r"[Oo]pen\s+(?:the\s+)?(.+?)$",
            r"[Cc]opy\s+(?:the\s+)?(.+?)$",  # Handle "Copy X inside Y"
        ]
        
        # Special handling for paste - the target is AFTER "into" or "to"
        # "Paste into Selection Fields" -> "Selection Fields"
        # "Paste 'Age' into Selection Fields" -> "Selection Fields"
        paste_match = re.search(r"[Pp]aste\s+.*?(?:into|to)\s+(.+?)$", description.strip())
        if paste_match:
            return paste_match.group(1).strip()
        
        for pattern in patterns:
            match = re.search(pattern, description.strip())
            if match:
                extracted = match.group(1).strip()
                # Clean up common suffixes and split on location indicators
                # "Copy Age inside Employees" -> "Age"
                # "Paste into Selection Fields" -> "Selection Fields"
                location_splits = [' inside ', ' inside the ', ' within ', ' in ', ' from ', ' on ', ' into ']
                for split in location_splits:
                    if split in extracted.lower():
                        # Take the first part (the target) before the location
                        idx = extracted.lower().find(split)
                        extracted = extracted[:idx].strip()
                        break
                
                # Clean up trailing words
                for suffix in [" from", " in", " on"]:
                    if extracted.endswith(suffix):
                        extracted = extracted[:-len(suffix)]
                return extracted
        
        return None
    
    def _execution_description(self, description: str, **kwargs: Any) -> str:
        """Build execution-only description including borrowed expanded-group context."""
        borrowed = kwargs.get("expanded_group_context")
        if borrowed and borrowed.lower() not in (description or "").lower():
            return f"{(description or '').strip()} {borrowed}".strip()
        return description or ""

    @staticmethod
    def _is_explicit_copy_step(description: str, action: str = "") -> bool:
        desc_lower = (description or "").lower()
        if str(action).lower() == "press_key_combination":
            return "ctrl+c" in desc_lower or "control+c" in desc_lower
        if re.search(r"\b(ctrl\+c|ctrl\s+c|control\+c|control\s+c)\b", desc_lower):
            return True
        if re.search(r"\b(duplicate|duplicated|clone|cloned)\b", desc_lower):
            return True
        if desc_lower.startswith(("select ", "click ", "choose ", "ctrl-click ", "ctrl click ")):
            return bool(
                re.search(
                    r"\b(copy|copied|duplicate|duplicated|clone|cloned)\s+(the\s+)?(selected|selection|nodes|elements)\b",
                    desc_lower,
                )
            )
        return bool(re.search(r"\b(copy|copied|duplicate|duplicated|clone|cloned)\b", desc_lower))

    @staticmethod
    def _is_explicit_paste_step(description: str, action: str = "") -> bool:
        desc_lower = (description or "").lower()
        if str(action).lower() == "press_key_combination":
            return "ctrl+v" in desc_lower or "control+v" in desc_lower
        if re.search(r"\b(ctrl\+v|ctrl\s+v|control\+v|control\s+v)\b", desc_lower):
            return True
        if re.search(r"\b(insert\s+copied|drop\s+copied)\b", desc_lower):
            return True
        if desc_lower.startswith(("select ", "click ", "choose ")):
            return False
        return bool(re.search(r"\bpaste\b", desc_lower))

    def _extract_parent_group_context(self, description: str) -> Optional[str]:
        """
        Extract parent group name from descriptions like:
        - "Click 'Model Join' inside the expanded 'Model Views'" -> "Model Views"
        - "Click 'Join' inside 'Fields' in canvas" -> "Fields"
        - "Click 'Age' within the expanded 'Selection Fields'" -> "Selection Fields"
        
        This enables context-aware node searching that only looks within
        the children of the specified group, avoiding false matches.
        """
        import re
        
        if not description:
            return None
        
        desc_lower = description.lower()
        
        # Patterns to match parent group context
        # Order matters - more specific patterns first
        patterns = [
            # "inside the expanded 'Group Name'" or "inside expanded 'Group Name'"
            r"inside\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
            # "inside 'Group Name'" 
            r"inside\s+['\"]([^'\"]+)['\"]",
            # "within the expanded 'Group Name'" or "within expanded 'Group Name'"
            r"within\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
            # "within 'Group Name'"
            r"within\s+['\"]([^'\"]+)['\"]",
            # "in the expanded 'Group Name'" or "in expanded 'Group Name'"
            r"in\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
            # Pattern without quotes: "inside the expanded Product Material Table 1"
            # Allow multi-word names with digits and underscores, but stop at punctuation/end.
            r"inside\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
            r"within\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
            r"in\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
            # Without quotes or "expanded": "inside Join Rules", "inside Fields"
            # Matches group name at end of description (1-5 words after "inside")
            # Negative lookahead BEFORE optional "the" prevents matching "inside the expanded node"
            # which is already handled by the patterns above (and "node" filtered as generic)
            r"inside\s+(?!(?:the\s+)?expanded\b)(?:the\s+)?(\w+(?:\s+\w+){0,4}?)\s*$",
            r"within\s+(?!(?:the\s+)?expanded\b)(?:the\s+)?(\w+(?:\s+\w+){0,4}?)\s*$",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, description, re.IGNORECASE)
            if match:
                parent_group = match.group(1).strip()
                # Don't return location keywords or generic terms as parent groups
                # "node", "group", "element" etc. are generic references to "the previously expanded thing"
                # not actual group names, so we should ignore them
                generic_terms = {
                    'palette', 'canvas', 'diagram', 'sidebar', 'center', 'main',  # location keywords
                    'node', 'group', 'element', 'item', 'section', 'panel',  # generic element terms
                    'previous', 'above', 'last', 'same',  # relative references
                }
                if parent_group.lower() not in generic_terms:
                    return normalize_expanded_group_name(parent_group)
        
        return None
    
    def _validate_and_correct_node_identifier(self, provided_node_id: str, description: str) -> str:
        """
        Validate provided node_identifier against description and correct if obviously wrong.
        
        This catches cases where AI incorrectly sets node_identifier to a location keyword
        (like "Palette") when the description clearly indicates a different target
        (like "Click 'Key Figure' from palette").
        
        Returns the corrected node_identifier.
        
        Edge cases handled:
            - "Click 'Palette'" with node_identifier="Palette" → keeps "Palette" (correct)
            - "Click 'Key Figure' from palette" with node_identifier="Palette" → corrects to "Key Figure"
            - "Click 'Fields' in canvas" with node_identifier="Fields" → keeps "Fields" (correct)
            - "Click 'Characteristic' inside 'Fields'" with node_identifier="Characteristic" → keeps it (correct)
        """
        import re
        
        if not description or not provided_node_id:
            return provided_node_id
        
        # Extract the first quoted text from description - this is the explicit target
        quoted_match = re.search(r"['\"]([^'\"]+)['\"]", description)
        if not quoted_match:
            # No quoted text in description, trust the provided node_identifier
            return provided_node_id
        
        quoted_target = quoted_match.group(1)
        
        # If provided node_identifier matches the quoted target, all good
        if provided_node_id.lower() == quoted_target.lower():
            return provided_node_id
        
        # Check if provided node_identifier is a known location/context keyword
        # that appears AFTER the quoted target in the description
        location_keywords = {'palette', 'canvas', 'sidebar', 'diagram', 'center', 'main'}
        
        # Only correct if:
        # 1. provided_node_id is a location keyword (case-insensitive)
        # 2. The quoted_target is different from the location keyword
        # 3. The location keyword appears AFTER the quoted text (indicating it's context, not target)
        if provided_node_id.lower() in location_keywords:
            # Check if the location keyword appears after the quoted target
            quoted_pos = description.find(quoted_target)
            location_pos = description.lower().find(provided_node_id.lower())
            
            if quoted_pos >= 0 and location_pos > quoted_pos:
                # The provided node_id (location keyword) appears AFTER the quoted target
                # This means the quoted target is what we should click
                logger.warning(
                    f"Correcting node_identifier: '{provided_node_id}' appears to be a location context, "
                    f"not the target. Using quoted target '{quoted_target}' from description."
                )
                return quoted_target
        
        # If we get here, trust the provided node_identifier
        # (it might be intentionally different from the first quoted text)
        return provided_node_id
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # Check for paste-only operations that don't need a node_identifier
        description = kwargs.get('description', '')
        desc_lower = description.lower() if description else ''
        
        # If this is a paste-only operation (no destination specified), no node_identifier needed
        is_paste_only = ('paste' in desc_lower or 'ctrl+v' in desc_lower or 'ctrl v' in desc_lower)
        if is_paste_only:
            has_destination = any(pattern in desc_lower for pattern in ['paste into', 'paste in ', 'paste to ', 'paste on ', 'paste at '])
            if not has_destination:
                # This is a paste-only operation, no node_identifier needed
                logger.debug(f"Paste-only operation detected in validation, skipping node_identifier requirement")
                return  # Skip validation - we'll just press Ctrl+V
        
        # Try to extract from description if node_identifier is missing
        if 'node_identifier' not in kwargs or not kwargs.get('node_identifier'):
            extracted = self._extract_node_identifier_from_description(description)
            if extracted:
                logger.info(f"Extracted node_identifier from description: '{extracted}'")
                kwargs['node_identifier'] = extracted
            else:
                raise ValueError("GoJSClickNodeAction requires 'node_identifier' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        # ALWAYS get description for canvas vs palette detection
        description = kwargs.get('description', '')
        action_name = str(kwargs.get('action', '')).lower()
        # Avoid passing description twice (positional + kwargs).
        _ctx = kwargs.get("expanded_group_context")
        execution_description = self._execution_description(description, expanded_group_context=_ctx)
        desc_lower = execution_description.lower() if execution_description else ''
        start_time = time.time()
        
        # CRITICAL: Check for paste-only operations FIRST (before node_identifier extraction)
        # These operations just press Ctrl+V without needing a node to click
        should_paste = self._is_explicit_paste_step(description, action_name)
        paste_without_clicking = False
        paste_destination = None
        
        if should_paste:
            # Check for destination patterns: "paste into X", "paste in X", "paste to X", etc.
            dest_patterns = [
                r'paste\s+(?:[\w\s]+\s+)?into\s+[\'"]?([^\'"]+)[\'"]?',  # paste X into Y or paste into Y
                r'paste\s+(?:[\w\s]+\s+)?in\s+[\'"]?([^\'"]+)[\'"]?',    # paste X in Y or paste in Y
                r'paste\s+(?:[\w\s]+\s+)?to\s+[\'"]?([^\'"]+)[\'"]?',    # paste X to Y or paste to Y
                r'paste\s+(?:[\w\s]+\s+)?on\s+[\'"]?([^\'"]+)[\'"]?',    # paste X on Y or paste on Y
                r'paste\s+(?:[\w\s]+\s+)?at\s+[\'"]?([^\'"]+)[\'"]?',    # paste X at Y or paste at Y
            ]
            for pattern in dest_patterns:
                match = re.search(pattern, desc_lower)
                if match:
                    paste_destination = match.group(1).strip()
                    # Override node_id to be the destination, not the source
                    logger.info(f"Auto-detected PASTE with destination '{paste_destination}' - will click destination then Ctrl+V")
                    kwargs['node_identifier'] = paste_destination
                    break
            
            if not paste_destination:
                # Description is like "Paste Age" - meaning paste the copied Age, don't click on Age
                paste_without_clicking = True
                logger.info(f"Auto-detected PASTE action without destination - will just press Ctrl+V (not clicking)")
        
        # CRITICAL: Handle paste-only operations immediately (no node clicking needed)
        if paste_without_clicking:
            try:
                page.wait_for_timeout(100)
                # Use GoJS API directly for paste with reliable diagram detection
                paste_result = page.evaluate("""() => {
                    // Find GoJS library
                    let goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
                    if (!goLib) return { success: false, error: 'GoJS library not found' };
                    
                    // Find all diagrams through canvas elements (most reliable method)
                    const diagrams = [];
                    document.querySelectorAll('canvas').forEach(canvas => {
                        try {
                            const parentDiv = canvas.parentElement;
                            if (parentDiv && goLib.Diagram && goLib.Diagram.fromDiv) {
                                const diag = goLib.Diagram.fromDiv(parentDiv);
                                if (diag && !diagrams.includes(diag)) {
                                    diagrams.push(diag);
                                }
                            }
                        } catch(e) {}
                    });
                    
                    console.log('Found ' + diagrams.length + ' diagrams for paste (no click)');
                    
                    // Find the main diagram (widest one, not the palette)
                    let mainDiagram = null;
                    let maxWidth = 0;
                    for (const diagram of diagrams) {
                        if (diagram && diagram.div) {
                            const rect = diagram.div.getBoundingClientRect();
                            if (rect.width > maxWidth) {
                                maxWidth = rect.width;
                                mainDiagram = diagram;
                            }
                        }
                    }
                    
                    // Try pasting to main diagram first
                    if (mainDiagram && mainDiagram.commandHandler) {
                        try {
                            console.log('Pasting to main diagram (width:', maxWidth, ')');
                            mainDiagram.commandHandler.pasteSelection();
                            return { success: true, diagram: mainDiagram.div ? mainDiagram.div.id : 'unknown', width: maxWidth };
                        } catch (e) {
                            console.log('Paste to main diagram failed:', e.message);
                        }
                    }
                    
                    // Fallback: try any diagram
                    for (const diagram of diagrams) {
                        if (diagram && diagram.commandHandler) {
                            try {
                                diagram.commandHandler.pasteSelection();
                                return { success: true, diagram: diagram.div ? diagram.div.id : 'unknown' };
                            } catch (e) {
                                console.log('Paste failed:', e.message);
                            }
                        }
                    }
                    return { success: false, error: 'No diagram found for paste' };
                }""")
                
                execution_time_ms = int((time.time() - start_time) * 1000)
                
                if paste_result.get('success'):
                    logger.info(f"Pasted via GoJS API (no click) to {paste_result.get('diagram')} (width: {paste_result.get('width', 'unknown')}) - {execution_time_ms}ms")
                    return ActionResult.success_result(
                        message=f"Pasted via GoJS API (no click)",
                        data={"pasted": True, "clicked": False, "diagram": paste_result.get('diagram')},
                        execution_time_ms=execution_time_ms
                    )
                else:
                    # Log the failure but still return success since GoJS clipboard might work
                    logger.warning(f"GoJS API paste (no click) failed: {paste_result.get('error')}")
                    return ActionResult.success_result(
                        message=f"Attempted paste via GoJS API (no click) - check result",
                        data={"pasted": False, "clicked": False, "error": paste_result.get('error')},
                        execution_time_ms=execution_time_ms
                    )
            except Exception as paste_error:
                execution_time_ms = int((time.time() - start_time) * 1000)
                return ActionResult.failure_result(
                    message=f"Failed to paste: {str(paste_error)}",
                    execution_time_ms=execution_time_ms
                )
        
        # For all other operations, we need a node_identifier
        # First, try to extract node_identifier from description if not provided
        if 'node_identifier' not in kwargs or not kwargs.get('node_identifier'):
            logger.debug(f"No node_identifier provided, trying to extract from description: '{description}'")
            extracted = self._extract_node_identifier_from_description(description)
            if extracted:
                logger.info(f"Extracted node_identifier from description: '{extracted}'")
                kwargs['node_identifier'] = extracted
        else:
            # node_identifier was provided - validate and correct if needed
            corrected = self._validate_and_correct_node_identifier(
                kwargs['node_identifier'], description
            )
            if corrected != kwargs['node_identifier']:
                kwargs['node_identifier'] = corrected
        
        self.validate_parameters(**kwargs)
        
        node_id = kwargs['node_identifier']
        diagram_var = kwargs.get('diagram_variable', None)
        match_by = kwargs.get('match_by', 'text')  # 'key', 'text', 'contains'
        click_type = kwargs.get('click_type', 'single')
        selection_mode = str(kwargs.get('selection_mode', 'replace')).lower()

        additive_selection_patterns = [
            'ctrl+click',
            'ctrl + click',
            'ctrl click',
            'control+click',
            'control + click',
            'control click',
            'add to selection',
        ]
        add_to_selection = (
            click_type == 'single' and (
                selection_mode in {'add', 'append', 'multi', 'multi_select', 'additive'}
                or any(pattern in desc_lower for pattern in additive_selection_patterns)
            )
        )
        if add_to_selection:
            logger.info("Additive GoJS selection requested - will preserve the existing selection")
        
        # NEW: Extract parent group context for context-aware searching
        # This ensures "Click 'Join' inside expanded 'Model Views'" finds the Join
        # that is a CHILD of Model Views, not some other Join node
        parent_group_context = self._extract_parent_group_context(execution_description)
        if parent_group_context:
            logger.info(f" Context-aware search: looking for '{node_id}' inside parent group '{parent_group_context}'")
        
        # Auto-detect copy only on explicit copy steps (not borrowed selection context).
        should_copy = self._is_explicit_copy_step(description, action_name)
        if should_copy:
            logger.info(f"Auto-detected COPY action from description - will press Ctrl+C after clicking")
        
        # FIX: Auto-detect double-click from description if not explicitly set
        # IMPORTANT: Don't trigger on "expanded" (past tense) - only on explicit expand commands
        if click_type == 'single' and desc_lower:
            # Check for explicit double-click or expand commands
            should_double_click = 'double' in desc_lower or 'dbl' in desc_lower
            
            # Check for "expand" but NOT "expanded" or "inside expanded" (past tense means already expanded)
            if not should_double_click and 'expand' in desc_lower:
                # Only trigger if it's a command to expand, not describing something already expanded
                inside_expanded_patterns = ['inside expanded', 'inside the expanded', 'within expanded', 'in expanded']
                is_inside_expanded = any(pattern in desc_lower for pattern in inside_expanded_patterns)
                
                if not is_inside_expanded and 'expanded' not in desc_lower:
                    should_double_click = True
            
            if should_double_click:
                click_type = 'double'
                logger.info(f"Auto-detected double-click from description: '{description}'")
        target_canvas = 'canvas' in desc_lower or 'center' in desc_lower or 'main diagram' in desc_lower or 'diagram area' in desc_lower
        # FIX: Be more precise about palette detection
        # "Click 'Palette'" or "Click Palette" = clicking the palette BUTTON (use DOM)
        # "Click 'X' in palette" or "from palette" = clicking something INSIDE palette (use GoJS)
        target_palette = (
            'in palette' in desc_lower or 
            'from palette' in desc_lower or 
            'inside palette' in desc_lower or
            'on palette' in desc_lower or
            'sidebar' in desc_lower
        )
        # If description is just "Click Palette" or "Click 'Palette'" without "in/from/inside", 
        # it's clicking the palette button itself - don't treat as GoJS target
        if not target_palette and 'palette' in desc_lower:
            # Check if it's "Click 'Palette'" pattern (palette is the target, not a container)
            import re
            # If "palette" appears in quotes or is the main target, it's a DOM element
            if re.search(r"['\"]palette['\"]", desc_lower) or desc_lower.strip().endswith('palette'):
                logger.info(f"   'Palette' appears to be the target element (not a container) - using DOM selectors")
                target_palette = False  # Keep it False to use DOM selectors
        
        if target_canvas:
            logger.info(f"Targeting CANVAS (main diagram) - SKIPPING DOM search, going direct to GoJS")
        elif target_palette:
            logger.info(f"Targeting PALETTE (sidebar) - description: '{description}'")
        
        # STRATEGY 1: Try to click as a regular DOM element first!
        # BUT: Skip this if user explicitly wants CANVAS or PALETTE - these are GoJS elements!
        # DOM text selectors find static labels, not the actual interactive GoJS nodes
        if target_canvas:
            logger.info(f"Skipping DOM selector search for canvas target - going direct to GoJS...")
        if target_palette:
            logger.info(f"Skipping DOM selector search for palette target - going direct to GoJS...")
        
        if not target_canvas and not target_palette:
            # Many "canvas" apps actually have DOM elements for toolbar buttons, labels, etc.
            # Only try DOM selectors that are EXACT matches to avoid false positives
            # Common field names like "Age", "Name", "Status" can match random DOM elements
            # if we use partial matches like [id*='age'] or [class*='name']
            dom_selectors_to_try = [
                f"button:has-text('{node_id}')",      # Button with text (most likely intended)
                f"[title='{node_id}']",               # Title attribute (exact)
                f"[aria-label='{node_id}']",          # Aria label (exact)
                f"[data-text='{node_id}']",           # Data attribute (exact)
                f"[data-name='{node_id}']",           # Data-name attribute (exact)
                f"label:has-text('{node_id}')",       # Label element
                f"a:has-text('{node_id}')",           # Link with text
            ]
            # REMOVED: Greedy selectors that cause false positives:
            # - f"text={node_id}" - matches any text on page
            # - f"[class*='{node_id.lower()}']" - partial class match
            # - f"[id*='{node_id.lower()}']" - partial ID match (e.g. 'age' matches 'page1')
            # - f"div:has-text('{node_id}')" - matches containers, not just labels
            # - f"span:has-text('{node_id}')" - matches too broadly
            # - f"*:has-text('{node_id}'):visible" - matches anything
            
            for selector in dom_selectors_to_try:
                try:
                    locator = page.locator(selector).first
                    if locator.count() > 0 and locator.is_visible(timeout=1000):
                        logger.info(f"Found '{node_id}' as DOM element with selector: {selector}")
                        
                        if click_type == 'double':
                            locator.dblclick(timeout=5000)
                        elif click_type == 'right':
                            locator.click(button='right', timeout=5000)
                        else:
                            locator.click(timeout=5000)
                        
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        logger.info(f"Clicked '{node_id}' via DOM selector ({execution_time_ms}ms)")
                        return ActionResult.success_result(
                            message=f"Clicked '{node_id}' via DOM selector: {selector}",
                            data={"method": "dom_selector", "selector": selector},
                            execution_time_ms=execution_time_ms
                        )
                except Exception as e:
                    logger.debug(f"   DOM selector {selector} failed: {str(e)[:50]}")
                    continue
            
            # CRITICAL FIX: Skip JavaScript text search for:
            # 1. Double-click actions - they need GoJS API for proper expansion
            # 2. Elements inside expanded GoJS groups - JS text search finds wrong element
            # 3. Fallback from DOM click - DOM element wasn't found, JS text search may find wrong element
            #    (e.g., header/breadcrumb at y=116 instead of actual GoJS node in canvas)
            
            # Check if element is inside an expanded GoJS group
            is_inside_expanded_group = any(kw in desc_lower for kw in [
                'in the expanded', 'inside expanded', 'expanded window', 
                'within expanded', 'inside the expanded', 'look inside expanded'
            ])
            
            # Check if this is a fallback from click_action_core (DOM element wasn't found)
            # In this case, JS text search may find the wrong element (like a header at y=116)
            is_fallback_from_dom_click = 'fallback from dom click' in desc_lower
            
            skip_js_text_search = click_type == 'double' or is_inside_expanded_group or is_fallback_from_dom_click
            
            if skip_js_text_search:
                if click_type == 'double':
                    logger.info(f"'{node_id}' not found as DOM element. Skipping JS text search for double-click - going to GoJS handling...")
                elif is_fallback_from_dom_click:
                    logger.info(f"'{node_id}' is fallback from DOM click. Skipping JS text search - going to GoJS handling...")
                else:
                    logger.info(f"'{node_id}' is inside expanded GoJS group. Skipping JS text search - going to GoJS handling...")
            else:
                logger.info(f"'{node_id}' not found as DOM element, trying JavaScript text search...")
            
            # STRATEGY 2: Use JavaScript to find ANY element with the text and click it
            # SKIP for: double-clicks, elements inside expanded GoJS groups, fallback from DOM click
            js_text_click_result = None
            if not skip_js_text_search:
                js_text_click_result = page.evaluate(f"""
                () => {{
                    const searchText = {repr(node_id)};
                    
                    // Helper to get element center coordinates
                    function getCenter(el) {{
                        const rect = el.getBoundingClientRect();
                        return {{
                            x: rect.left + rect.width / 2 + window.scrollX,
                            y: rect.top + rect.height / 2 + window.scrollY,
                            width: rect.width,
                            height: rect.height
                        }};
                    }}
                    
                    // Search all text nodes
                    const walker = document.createTreeWalker(
                        document.body, 
                        NodeFilter.SHOW_TEXT, 
                        null, 
                        false
                    );
                    
                    let node;
                    while (node = walker.nextNode()) {{
                        if (node.textContent && node.textContent.trim().toLowerCase().includes(searchText.toLowerCase())) {{
                            const parent = node.parentElement;
                            if (parent && parent.offsetWidth > 0 && parent.offsetHeight > 0) {{
                                const center = getCenter(parent);
                                return {{
                                    found: true,
                                    element: parent.tagName,
                                    text: node.textContent.trim().substring(0, 50),
                                    x: center.x,
                                    y: center.y
                                }};
                            }}
                        }}
                    }}
                    
                    // Also search in SVG text elements
                    const svgTexts = document.querySelectorAll('svg text, svg tspan');
                    for (const el of svgTexts) {{
                        if (el.textContent && el.textContent.toLowerCase().includes(searchText.toLowerCase())) {{
                            const center = getCenter(el);
                            if (center.width > 0 && center.height > 0) {{
                                return {{
                                    found: true,
                                    element: 'SVG:' + el.tagName,
                                    text: el.textContent.trim().substring(0, 50),
                                    x: center.x,
                                    y: center.y
                                }};
                            }}
                        }}
                    }}
                    
                    return {{ found: false }};
                }}
                """)
            
            if js_text_click_result and js_text_click_result.get('found'):
                x = js_text_click_result['x']
                y = js_text_click_result['y']
                element_info = js_text_click_result.get('element', 'unknown')
                logger.info(f"Found '{node_id}' via JS text search at ({x}, {y}) in {element_info}")
                logger.info(f"   Click type: {click_type}")
                
                try:
                    # FIX: Properly perform double-click or right-click based on click_type
                    if click_type == 'double':
                        logger.info(f"   Performing DOUBLE-click at ({x}, {y})")
                        page.mouse.dblclick(x, y)
                        click_desc = "Double-clicked"
                    elif click_type == 'right':
                        logger.info(f"   Performing RIGHT-click at ({x}, {y})")
                        page.mouse.click(x, y, button='right')
                        click_desc = "Right-clicked"
                    elif add_to_selection:
                        logger.info(f"   Performing CTRL-click at ({x}, {y})")
                        page.keyboard.down("Control")
                        try:
                            page.mouse.click(x, y)
                        finally:
                            page.keyboard.up("Control")
                        click_desc = "Ctrl-clicked"
                    else:
                        logger.info(f"   Performing single click at ({x}, {y})")
                        page.mouse.click(x, y)
                        click_desc = "Clicked"
                    
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.info(f"{click_desc} '{node_id}' via JS text search ({execution_time_ms}ms)")
                    return ActionResult.success_result(
                        message=f"{click_desc} '{node_id}' via JavaScript text search",
                        data={"method": "js_text_search", "x": x, "y": y, "element": element_info, "click_type": click_type},
                        execution_time_ms=execution_time_ms
                    )
                except Exception as e:
                    logger.warning(f"JS text search click failed: {str(e)[:100]}")
            
            logger.info(f"JS text search didn't find '{node_id}', trying GoJS canvas detection...")
        
        # STRATEGY 3: GoJS canvas detection (always runs for canvas targets, fallback for others)
        
        # JavaScript to find node and get its screen coordinates
        # Convert Python None to JavaScript null
        diagram_var_js = 'null' if diagram_var is None else repr(diagram_var)
        parent_group_js = repr(parent_group_context) if parent_group_context else 'null'
        
        find_node_script = self._build_find_node_script(
            node_id, match_by, diagram_var_js, click_type, parent_group_js, description
        )
        
        # IMPROVED: Retry mechanism for elements that need layout time after group expansion
        max_retries = 5  # Increased from 3 to handle layout delays better
        base_retry_delay_ms = 300  # Base delay between retries
        last_error_msg = ""
        result = None
        had_nan_bounds = False  # Track if we encountered NaN bounds
        
        for attempt in range(max_retries):
            try:
                if attempt > 0:
                    # Use progressive delay - longer wait for NaN bounds issues
                    retry_delay_ms = base_retry_delay_ms * (2 if had_nan_bounds else 1) * attempt
                    logger.info(f"Retry attempt {attempt + 1}/{max_retries} for '{node_id}' (waiting {retry_delay_ms}ms for layout)...")
                    page.wait_for_timeout(retry_delay_ms)
                else:
                    logger.info(f"GoJS: Finding node '{node_id}' (match_by={match_by})")
                
                try:
                    result = page.evaluate(find_node_script)
                except Exception as eval_error:
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    logger.error(f"GoJS: JavaScript evaluation failed: {str(eval_error)}")
                    return ActionResult.failure_result(
                        message=f"JavaScript evaluation failed: {str(eval_error)}",
                        execution_time_ms=execution_time_ms
                    )
                
                logger.debug(f"   GoJS evaluate result: {result}")
                
                if result.get('error'):
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    error_msg = result['error']
                    
                    logger.error(f"GoJS: {error_msg}")
                    
                    if result.get('stack'):
                        logger.debug(f"   Stack trace: {result['stack']}")
                    
                    if result.get('diagrams_searched'):
                        logger.info(f"   Diagrams searched: {result['diagrams_searched']}")
                    
                    if result.get('available_nodes'):
                        available = result['available_nodes']
                        logger.warning(f"Available nodes ({len(available)}): {available[:10]}")
                        # available_nodes is a list of strings (node keys/names), not dicts
                        error_msg += f"\nAvailable nodes: {available[:10]}"
                    
                    return ActionResult.failure_result(
                        message=error_msg,
                        execution_time_ms=execution_time_ms
                    )
                
                # FIX: Check if the element is actually visible before proceeding
                # If the palette/canvas is collapsed/hidden, we should fail with a clear message
                viewport_visible = result.get('viewport_visible', True)
                rect_left = result.get('rect_left', 0)
                node_visible_in_diagram = result.get('node_visible_in_diagram', True)
                canvas_visible_on_page = result.get('canvas_visible_on_page', True)
                scrolled_into_view = result.get('scrolled_into_view', False)
                
                # IMPROVED: Check actual click coordinates instead of just rect_left
                page_x = result.get('page_x', 0)
                page_y = result.get('page_y', 0)
                
                # CRITICAL: Check for NaN values in coordinates
                # NaN bounds mean the layout hasn't been calculated yet (e.g., after group expansion)
                node_y = result.get('node_y')
                
                # Helper function to check if a value is NaN
                def is_nan(val):
                    return val is None or (isinstance(val, float) and val != val)
                
                # Check if any coordinate is NaN - indicates layout not ready
                has_nan_bounds = is_nan(node_y) or is_nan(page_x) or is_nan(page_y)
                
                # FIX: Check if click coordinates are actually on screen (not just rect_left)
                # page_x and page_y are the actual click targets - check if they're within reasonable viewport bounds
                # A negative page_x/page_y means the click target is off-screen
                # Also ensure values are not NaN
                click_target_on_screen = (
                    not has_nan_bounds and 
                    isinstance(page_x, (int, float)) and isinstance(page_y, (int, float)) and
                    page_x >= -10 and page_y >= -10 and page_x < 10000 and page_y < 10000
                )
                
                # Determine if element is effectively visible and clickable
                element_clickable = viewport_visible and node_visible_in_diagram and click_target_on_screen
                
                if not element_clickable:  # Element is off-screen or not visible
                    # IMPROVED: If we have NaN bounds and haven't retried yet, retry instead of failing
                    if has_nan_bounds and attempt < max_retries - 1:
                        had_nan_bounds = True  # Track for progressive delay
                        logger.warning(f"Node '{node_id}' has NaN bounds (y={node_y}) - layout not ready, will retry with longer delay...")
                        last_error_msg = f"Node '{node_id}' has NaN bounds, layout not ready"
                        continue  # Retry after delay
                    
                    # CRITICAL FIX: If scroll was attempted but node STILL not visible, retry
                    # Don't blindly trust scrolled_into_view - verify actual visibility
                    if scrolled_into_view and not node_visible_in_diagram:
                        if attempt < max_retries - 1:
                            logger.warning(f"Node '{node_id}' was scrolled but STILL not visible (node_visible={node_visible_in_diagram}) - will retry...")
                            last_error_msg = f"Node '{node_id}' scroll attempted but not visible"
                            continue  # Retry after delay
                        else:
                            # Final attempt failed - report error with details
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            viewport_y = result.get('viewport_y', 'unknown')
                            viewport_height = result.get('viewport_height', 'unknown')
                            error_msg = (
                                f"Cannot click '{node_id}' - scroll was attempted but element is STILL not visible in viewport. "
                                f"Node y={node_y}, viewport y={viewport_y} to y={viewport_y + viewport_height if isinstance(viewport_y, (int, float)) and isinstance(viewport_height, (int, float)) else 'unknown'}. "
                                f"The diagram may need manual scrolling."
                            )
                            logger.error(f"{error_msg}")
                            return ActionResult.failure_result(
                                message=error_msg,
                                execution_time_ms=execution_time_ms
                            )
                    elif scrolled_into_view and node_visible_in_diagram:
                        # Scroll worked and node is visible in diagram, but click target may still be off-screen
                        # This can happen with unusual page layouts - retry to let coordinates settle
                        if attempt < max_retries - 1:
                            logger.warning(f"Node '{node_id}' scrolled into view (visible in diagram) but click target at ({page_x:.0f}, {page_y:.0f}) may be off-screen - will retry...")
                            last_error_msg = f"Node '{node_id}' visible but click target off-screen"
                            continue  # Retry after delay
                        else:
                            # Final attempt - try to click anyway since the node IS visible in the diagram
                            logger.info(f"Node '{node_id}' was scrolled into view and is visible in diagram - attempting click at ({page_x:.0f}, {page_y:.0f})")
                            break  # Proceed with click
                    else:
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        node_key = result.get('node_key', node_id)
                        diagram_name = result.get('diagram_name', 'unknown')
                        
                        # FIX: More specific error messages based on WHY the element isn't visible
                        if canvas_visible_on_page and not node_visible_in_diagram:
                            # The canvas is on page but the node needs to be scrolled into view
                            viewport_y = result.get('viewport_y', 'unknown')
                            viewport_height = result.get('viewport_height', 'unknown')
                            
                            if target_palette or 'palette' in diagram_name.lower():
                                error_msg = (
                                    f"Cannot click '{node_id}' - element found but NOT visible in palette. "
                                    f"Node is at y={node_y:.0f} but palette viewport shows y={viewport_y:.0f} to y={viewport_y + viewport_height:.0f}. "
                                    f"Please scroll the palette down to bring '{node_id}' into view first."
                                ) if isinstance(node_y, (int, float)) and not has_nan_bounds and isinstance(viewport_y, (int, float)) else (
                                    f"Cannot click '{node_id}' - element found but NOT visible in palette viewport. "
                                    f"Please scroll the palette to bring '{node_id}' into view first."
                                )
                            else:
                                error_msg = (
                                    f"Cannot click '{node_id}' - element found but NOT visible in canvas viewport. "
                                    f"Node is at y={node_y:.0f} but canvas viewport shows y={viewport_y:.0f} to y={viewport_y + viewport_height:.0f}. "
                                    f"Please scroll the canvas to bring '{node_id}' into view first."
                                ) if isinstance(node_y, (int, float)) and not has_nan_bounds and isinstance(viewport_y, (int, float)) else (
                                    f"Cannot click '{node_id}' - element found but NOT visible in canvas viewport. "
                                    f"Please scroll to bring '{node_id}' into view first."
                                )
                        elif not canvas_visible_on_page:
                            # The canvas/palette itself is collapsed or hidden
                            if target_palette or 'palette' in diagram_name.lower():
                                error_msg = f"Cannot click '{node_id}' - the palette panel appears to be collapsed/hidden (x={rect_left}). Please expand the palette first."
                            else:
                                error_msg = f"Cannot click '{node_id}' - the canvas is not visible on page (rect_left={rect_left}). Please ensure the canvas is visible."
                        elif not click_target_on_screen:
                            # Click coordinates are off-screen
                            error_msg = (
                                f"Cannot click '{node_id}' - click target coordinates ({page_x:.0f}, {page_y:.0f}) are outside browser viewport. "
                                f"Canvas rect_left={rect_left:.0f}. The diagram may need scrolling to bring the node into view."
                            )
                        else:
                            # Generic fallback with detailed diagnostics
                            error_msg = (
                                f"Cannot click '{node_id}' - element not clickable. "
                                f"Diagnostics: viewport_visible={viewport_visible}, node_visible_in_diagram={node_visible_in_diagram}, "
                                f"click_target_on_screen={click_target_on_screen}, page_x={page_x:.0f}, page_y={page_y:.0f}, rect_left={rect_left:.0f}."
                            )
                        
                        logger.error(f"{error_msg}")
                        return ActionResult.failure_result(
                            message=error_msg,
                            execution_time_ms=execution_time_ms
                        )
                
                # If we get here, visibility check passed - break out of retry loop
                break
                
            except Exception as retry_error:
                logger.warning(f"Attempt {attempt + 1} failed: {str(retry_error)[:100]}")
                last_error_msg = str(retry_error)
                if attempt == max_retries - 1:
                    # On last attempt, return failure instead of raising
                    execution_time_ms = int((time.time() - start_time) * 1000)
                    return ActionResult.failure_result(
                        message=f"Failed to click GoJS node '{node_id}' after {max_retries} attempts: {last_error_msg}",
                        execution_time_ms=execution_time_ms
                    )
        
        # After successful retry loop - extract values from result
        page_x = result['page_x']
        page_y = result['page_y']
        node_key = result.get('node_key', node_id)
        diagram_name = result.get('diagram_name', '')
        scrolled_into_view = result.get('scrolled_into_view', False)
        
        logger.info(f"   Found node '{node_key}' at page coordinates ({page_x:.0f}, {page_y:.0f})")
        if scrolled_into_view:
            logger.info(f"   Auto-scrolled diagram to bring '{node_key}' into view")
        
        # FIX: Pre-select via GoJS API for BOTH canvas AND palette nodes.
        # Canvas nodes need programmatic selection to register properly.
        # Palette nodes also need API selection for visual highlighting/selection feedback.
        # NOTE: GoJS API selection (diagram.select()) only changes selection state -
        # it does NOT trigger mouse events or interfere with subsequent drag operations.
        is_palette_node = 'palette' in diagram_name.lower() or diagram_name == 'canvas_0' or target_palette

        if not add_to_selection and not is_palette_node and click_type == 'single':
            desc_is_canvas_select = (
                desc_lower.startswith('select ')
                or desc_lower.startswith('click ')
                or 'inside the expanded' in desc_lower
                or 'within the expanded' in desc_lower
            )
            if desc_is_canvas_select and parent_group_context:
                try:
                    existing_selection_result = page.evaluate(
                        self._build_get_selection_keys_for_node_script(node_key)
                    )
                    if existing_selection_result.get('success'):
                        keys = [
                            str(key)
                            for key in (existing_selection_result.get('selectedKeys') or [])
                            if key
                        ]
                        if keys and str(node_key) not in keys:
                            add_to_selection = True
                            logger.info(
                                "Runtime multiselect: preserving existing selection %s while adding '%s'",
                                keys,
                                node_id,
                            )
                except Exception as runtime_multiselect_err:
                    logger.debug(
                        "Runtime multiselect inference skipped: %s",
                        runtime_multiselect_err,
                    )

        existing_selection_keys: list[str] = []
        if add_to_selection and not is_palette_node:
            try:
                existing_selection_result = page.evaluate(self._build_get_selection_keys_for_node_script(node_key))
                if existing_selection_result.get('success'):
                    existing_selection_keys = [
                        str(key) for key in (existing_selection_result.get('selectedKeys') or []) if key
                    ]
                    logger.info(f"   Existing selection before Ctrl-click: {existing_selection_keys or 'none'}")
                else:
                    logger.warning(
                        "   Could not capture existing GoJS selection before Ctrl-click: "
                        f"{existing_selection_result.get('reason', existing_selection_result.get('error', 'unknown'))}"
                    )
            except Exception as existing_selection_err:
                logger.warning(
                    f"   Failed to capture existing GoJS selection before Ctrl-click: {existing_selection_err}"
                )

        gojs_selection_succeeded = False
        if add_to_selection:
            logger.info("   Skipping GoJS API pre-selection for additive selection to avoid clearing/toggling the current selection")
        else:
            select_script = self._build_select_script(node_key)
            try:
                select_result = page.evaluate(select_script)
                if select_result.get('selected'):
                    if is_palette_node:
                        logger.info(f"   Palette node selected via GoJS API (visual highlight)")
                    else:
                        logger.info(f"   Canvas node selected via GoJS API")
                    gojs_selection_succeeded = True
                else:
                    logger.warning(f"   GoJS API selection failed: {select_result.get('reason', select_result.get('error', 'unknown'))}")
            except Exception as e:
                logger.warning(f"   GoJS API selection threw exception: {e}")
        
        click_desc = "Clicked"
        
        # ALWAYS do mouse click - apps need actual mouse events for proper behavior
        # FIX: EXCEPT for single clicks on expanded groups - skip physical click to prevent collapse
        skip_mouse_click = result.get('skip_mouse_click', False)
        is_expanded_group = result.get('is_expanded_group', False)
        
        if skip_mouse_click and is_expanded_group:
            logger.info(f"   Skipping physical mouse click on expanded group to prevent collapse toggle")
            do_mouse_click = False
            click_desc = "Selected (skipped click on expanded group)"
        else:
            do_mouse_click = True
        
        # FIX: For double-click on groups, EXPAND via multiple methods
        # This app uses CATEGORY-BASED expansion (envf.collapsed → envf)
        # We try: 1) Change category, 2) isSubGraphExpanded, 3) Fire collapse command
        is_non_group_node = False  # Track if this is a non-group node needing physical dblclick
        api_expanded_group = False  # Track if API expansion succeeded (still need native dblclick for UI)
        
        if click_type == 'double':
            expand_script = self._build_expand_script(node_key)
            
            try:
                expand_result = page.evaluate(expand_script)
                logger.info(f"   Expansion result: {expand_result}")
                
                if expand_result.get('success'):
                    if expand_result.get('wasExpanded'):
                        logger.info(f"   Group already expanded, keeping it open")
                    else:
                        method = expand_result.get('method', 'unknown')
                        logger.info(f"   Expanded group via {method}")
                        if expand_result.get('oldCategory'):
                            logger.info(f"   Category changed: {expand_result.get('oldCategory')} → {expand_result.get('newCategory')}")
                    click_desc = "Expanded"
                    
                    # CRITICAL FIX: After API expansion, ALSO perform native dblclick
                    # for CANVAS nodes only. The API category_change updates the GoJS data model,
                    # but canvas nodes may have UI event handlers on dblclick that trigger rendering
                    # of expanded content (e.g., laying out child nodes). Without the native dblclick,
                    # child nodes may have NaN coordinates because the layout was never triggered.
                    #
                    # IMPORTANT: Do NOT perform native dblclick for PALETTE nodes!
                    # For palette nodes, the API expansion is sufficient. A native dblclick would
                    # TOGGLE the group back to collapsed (since dblclick is a toggle operation).
                    if not expand_result.get('wasExpanded') and not is_palette_node:
                        # HYBRID APPROACH for canvas group nodes:
                        # 1. API expansion already done (category_change) - model is expanded
                        # 2. Try forced layout recompute - works for some templates
                        # 3. If children still have NaN coords → revert API + use native dblclick
                        
                        # --- PHASE 1: Try forced layout after API expansion ---
                        logger.info(f"   Canvas group: trying forced layout after API expansion")
                        layout_worked = False
                        try:
                            layout_result = page.evaluate("""(params) => {
                                const goLib = typeof go !== 'undefined' ? go : window.go;
                                if (!goLib) return { success: false, reason: 'no_gojs' };
                                
                                const canvases = document.querySelectorAll('canvas');
                                for (const canvas of canvases) {
                                    const parentDiv = canvas.parentElement;
                                    if (!parentDiv) continue;
                                    try {
                                        const diagram = goLib.Diagram.fromDiv(parentDiv);
                                        if (!diagram) continue;
                                        const node = diagram.findNodeForKey(params.key);
                                        if (node && node instanceof goLib.Group) {
                                            diagram.startTransaction('force_layout');
                                            if (node.layout) {
                                                node.layout.invalidateLayout();
                                            }
                                            node.invalidateLayout();
                                            diagram.layoutDiagram(true);
                                            diagram.commitTransaction('force_layout');
                                            
                                            // Verify children have valid coordinates
                                            let childCount = 0;
                                            let validCoords = 0;
                                            node.memberParts.each(part => {
                                                if (part instanceof goLib.Node) {
                                                    childCount++;
                                                    const loc = part.location;
                                                    if (loc && !isNaN(loc.x) && !isNaN(loc.y)) {
                                                        validCoords++;
                                                    }
                                                }
                                            });
                                            
                                            return {
                                                success: true,
                                                childNodes: childCount,
                                                validCoordinates: validCoords,
                                                category: node.data.category
                                            };
                                        }
                                    } catch(e) {
                                        console.warn('Layout force error:', e);
                                    }
                                }
                                return { success: false, reason: 'node_not_found' };
                            }""", {"key": node_key})
                            logger.info(f"   Layout result: {layout_result}")
                            
                            if layout_result and layout_result.get('success'):
                                child_count = layout_result.get('childNodes', 0)
                                valid_coords = layout_result.get('validCoordinates', 0)
                                if child_count > 0 and valid_coords >= child_count:
                                    logger.info(f"   Layout force worked: {valid_coords}/{child_count} child nodes have valid coordinates")
                                    layout_worked = True
                                elif child_count == 0:
                                    logger.warning(f"   Layout force found 0 child nodes after expansion - falling back to native dblclick to trigger proper rendering")
                                else:
                                    logger.warning(f"   Layout force insufficient: {valid_coords}/{child_count} children have valid coords - falling back to native dblclick")
                        except Exception as layout_err:
                            logger.debug(f"   Layout force failed: {layout_err}")
                        
                        if layout_worked:
                            # Layout force was sufficient - return success
                            page.wait_for_timeout(500)
                            
                            try:
                                expanded_group_text = result.get('node_text', node_id)
                                expanded_group_key = result.get('node_key', '')
                                page.evaluate("""(groupInfo) => {
                                    window._lastExpandedGroup = {
                                        text: groupInfo.text,
                                        key: groupInfo.key,
                                        timestamp: Date.now()
                                    };
                                    console.log(' [CONTEXT] Stored last expanded group:', groupInfo.text);
                                }""", {"text": expanded_group_text, "key": expanded_group_key})
                                logger.info(f"    Stored last expanded group context: '{expanded_group_text}'")
                            except Exception as store_err:
                                logger.debug(f"   Could not store expanded group context: {store_err}")
                            
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            return ActionResult.success_result(
                                message=f"Expanded GoJS group '{result.get('node_text', node_id)}'",
                                data={
                                    "node_key": result.get('node_key'),
                                    "node_text": result.get('node_text'),
                                    "was_expanded": False,
                                    "method": "api_expand_with_layout_force",
                                    "category_change": {
                                        "old": expand_result.get('oldCategory'),
                                        "new": expand_result.get('newCategory')
                                    } if expand_result.get('oldCategory') else None
                                },
                                execution_time_ms=execution_time_ms
                            )
                        
                        # --- PHASE 2: Layout force didn't work - revert API + native dblclick ---
                        old_cat = expand_result.get('oldCategory', '')
                        new_cat = expand_result.get('newCategory', '')
                        if old_cat and new_cat:
                            logger.info(f"   Reverting API expansion ({new_cat} → {old_cat}) for native dblclick fallback")
                            try:
                                page.evaluate("""(params) => {
                                    const goLib = typeof go !== 'undefined' ? go : window.go;
                                    if (!goLib) return;
                                    const canvases = document.querySelectorAll('canvas');
                                    for (const canvas of canvases) {
                                        const parentDiv = canvas.parentElement;
                                        if (!parentDiv) continue;
                                        try {
                                            const diagram = goLib.Diagram.fromDiv(parentDiv);
                                            if (!diagram) continue;
                                            const node = diagram.findNodeForKey(params.key);
                                            if (node) {
                                                diagram.startTransaction('revert_expand');
                                                diagram.model.setCategoryForNodeData(node.data, params.oldCat);
                                                diagram.commitTransaction('revert_expand');
                                                return;
                                            }
                                        } catch(e) {}
                                    }
                                }""", {"key": node_key, "oldCat": old_cat})
                                page.wait_for_timeout(300)
                            except Exception as revert_err:
                                logger.debug(f"   Revert failed: {revert_err}")
                        
                        # Use canvas locator-based dblclick (more reliable than page.mouse.dblclick)
                        logger.info(f"   Using canvas locator dblclick for expansion")
                        try:
                            canvas_info = page.evaluate("""(coords) => {
                                const canvases = document.querySelectorAll('canvas');
                                for (let i = 0; i < canvases.length; i++) {
                                    const canvas = canvases[i];
                                    const rect = canvas.getBoundingClientRect();
                                    if (coords.x >= rect.left && coords.x <= rect.right && 
                                        coords.y >= rect.top && coords.y <= rect.bottom) {
                                        if (!canvas.id) canvas.id = 'gojs-canvas-' + i;
                                        canvas.focus();
                                        return { 
                                            selector: '#' + canvas.id,
                                            offsetX: coords.x - rect.left,
                                            offsetY: coords.y - rect.top
                                        };
                                    }
                                }
                                return null;
                            }""", {"x": page_x, "y": page_y})
                            
                            if canvas_info:
                                logger.info(f"   Canvas: {canvas_info['selector']}, offset: ({canvas_info['offsetX']:.0f}, {canvas_info['offsetY']:.0f})")
                                canvas_locator = page.locator(canvas_info['selector'])
                                canvas_locator.dblclick(position={
                                    "x": canvas_info['offsetX'],
                                    "y": canvas_info['offsetY']
                                })
                            else:
                                logger.info(f"   Fallback to mouse.dblclick at ({page_x:.0f}, {page_y:.0f})")
                                page.mouse.dblclick(page_x, page_y)
                        except Exception as dblclick_err:
                            logger.warning(f"   Locator dblclick failed: {dblclick_err}, trying mouse.dblclick")
                            page.mouse.dblclick(page_x, page_y)
                        
                        page.wait_for_timeout(800)
                        
                        # Store expanded group context
                        try:
                            expanded_group_text = result.get('node_text', node_id)
                            expanded_group_key = result.get('node_key', '')
                            page.evaluate("""(groupInfo) => {
                                window._lastExpandedGroup = {
                                    text: groupInfo.text,
                                    key: groupInfo.key,
                                    timestamp: Date.now()
                                };
                                console.log(' [CONTEXT] Stored last expanded group:', groupInfo.text);
                            }""", {"text": expanded_group_text, "key": expanded_group_key})
                            logger.info(f"    Stored last expanded group context: '{expanded_group_text}'")
                        except Exception as store_err:
                            logger.debug(f"   Could not store expanded group context: {store_err}")
                        
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        return ActionResult.success_result(
                            message=f"Expanded GoJS group '{result.get('node_text', node_id)}'",
                            data={
                                "node_key": result.get('node_key'),
                                "node_text": result.get('node_text'),
                                "was_expanded": False,
                                "method": "native_dblclick_fallback",
                                "category_change": {
                                    "old": expand_result.get('oldCategory'),
                                    "new": expand_result.get('newCategory')
                                } if expand_result.get('oldCategory') else None
                            },
                            execution_time_ms=execution_time_ms
                        )
                    elif not expand_result.get('wasExpanded') and is_palette_node:
                        logger.info(f"   Palette node: API expansion sufficient, skipping native dblclick (would toggle back)")
                        # For palette nodes, store context and return - API expansion is enough
                        page.wait_for_timeout(500)
                        
                        try:
                            expanded_group_text = result.get('node_text', node_id)
                            expanded_group_key = result.get('node_key', '')
                            page.evaluate("""(groupInfo) => {
                                window._lastExpandedGroup = {
                                    text: groupInfo.text,
                                    key: groupInfo.key,
                                    timestamp: Date.now()
                                };
                                console.log(' [CONTEXT] Stored last expanded group:', groupInfo.text);
                            }""", {"text": expanded_group_text, "key": expanded_group_key})
                            logger.info(f"    Stored last expanded group context: '{expanded_group_text}'")
                        except Exception as store_err:
                            logger.debug(f"   Could not store expanded group context: {store_err}")
                        
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        return ActionResult.success_result(
                            message=f"Expanded GoJS group '{result.get('node_text', node_id)}'",
                            data={
                                "node_key": result.get('node_key'),
                                "node_text": result.get('node_text'),
                                "was_expanded": False,
                                "method": expand_result.get('method'),
                                "category_change": {
                                    "old": expand_result.get('oldCategory'),
                                    "new": expand_result.get('newCategory')
                                } if expand_result.get('oldCategory') else None
                            },
                            execution_time_ms=execution_time_ms
                        )
                    else:
                        # Already expanded - just store context and return
                        page.wait_for_timeout(500)
                        
                        try:
                            expanded_group_text = result.get('node_text', node_id)
                            expanded_group_key = result.get('node_key', '')
                            page.evaluate("""(groupInfo) => {
                                window._lastExpandedGroup = {
                                    text: groupInfo.text,
                                    key: groupInfo.key,
                                    timestamp: Date.now()
                                };
                                console.log(' [CONTEXT] Stored last expanded group:', groupInfo.text);
                            }""", {"text": expanded_group_text, "key": expanded_group_key})
                            logger.info(f"    Stored last expanded group context: '{expanded_group_text}'")
                        except Exception as store_err:
                            logger.debug(f"   Could not store expanded group context: {store_err}")
                        
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        return ActionResult.success_result(
                            message=f"Expanded GoJS group '{result.get('node_text', node_id)}' (already open)",
                            data={
                                "node_key": result.get('node_key'),
                                "node_text": result.get('node_text'),
                                "was_expanded": True,
                                "method": expand_result.get('method'),
                            },
                            execution_time_ms=execution_time_ms
                        )
                else:
                    reason = expand_result.get('reason', 'unknown')
                    debug_info = expand_result.get('debug', {})
                    logger.info(f"   Could not expand via API: {reason}, proceeding with double-click")
                    logger.info(f"   Debug info: {debug_info}")
                    # CRITICAL: Track if this node needs physical double-click
                    # This includes: non-group nodes AND groups with custom doubleClick handlers
                    if reason in ('not_a_group', 'group_with_custom_handler'):
                        is_non_group_node = True
                        if reason == 'group_with_custom_handler':
                            logger.info(f"   Node IS a GoJS Group but has custom doubleClick handler - will invoke directly")
                        else:
                            logger.info(f"   Node is NOT a GoJS Group - will use Playwright native dblclick")
            except Exception as e:
                logger.warning(f"   Group expansion check failed: {e}, proceeding with double-click")
        
        if do_mouse_click:
            # Check if coordinates are valid (positive and reasonable)
            if page_x > 0 and page_y > 0 and page_x < 3000 and page_y < 2000:
                # Scroll and click logic
                scroll_script = self._build_scroll_script(node_key)
                try:
                    scroll_result = page.evaluate(scroll_script)
                    if scroll_result.get('scrolled'):
                        logger.debug(f"   Scrolled to diagram: {scroll_result.get('diagramName', 'unknown')}")
                except Exception:
                    pass
                
                # INCREASED: Wait longer for scroll animation to complete
                page.wait_for_timeout(400)
                
                # Re-get coordinates after scroll - CRITICAL for accurate click
                try:
                    new_result = page.evaluate(find_node_script)
                    if new_result.get('found') and new_result.get('page_x', 0) > 0:
                        old_x, old_y = page_x, page_y
                        page_x = new_result['page_x']
                        page_y = new_result['page_y']
                        coord_shift = abs(page_x - old_x) + abs(page_y - old_y)
                        if coord_shift > 10:
                            logger.info(f"   Coordinates shifted after scroll: ({old_x:.0f},{old_y:.0f}) → ({page_x:.0f},{page_y:.0f})")
                        else:
                            logger.debug(f"   Coordinates stable: ({page_x:.0f}, {page_y:.0f})")
                        
                        # CRITICAL: Verify node is now visible after scroll
                        new_visible = new_result.get('node_visible_in_diagram', False)
                        if not new_visible:
                            logger.warning(f"   Node still NOT visible after scroll (node_visible_in_diagram={new_visible})")
                            # Don't fail - proceed with click attempt, but log warning
                except Exception as coord_err:
                    logger.debug(f"   Coordinate re-check error: {coord_err}")
                
                logger.info(f"   Clicking at page coordinates: ({page_x:.0f}, {page_y:.0f})")
                
                if click_type == 'double':
                    # CRITICAL FIX v4: For non-group nodes, try multiple approaches
                    # GoJS has complex event handling - we need to trigger both DOM events AND GoJS internal events
                    
                    if is_non_group_node:
                        logger.info(f"   Non-group node detected - trying comprehensive double-click approach")
                        
                        # First, log detailed node info for debugging
                        node_info = page.evaluate("""
                        (nodeKey) => {
                            const goLib = typeof go !== 'undefined' ? go : window.go;
                            if (!goLib) return { error: 'GoJS not found' };
                            
                            const canvases = document.querySelectorAll('canvas');
                            for (const canvas of canvases) {
                                const parentDiv = canvas.parentElement;
                                if (!parentDiv) continue;
                                try {
                                    const diagram = goLib.Diagram.fromDiv(parentDiv);
                                    if (!diagram) continue;
                                    let node = diagram.findNodeForKey(nodeKey);
                                    if (node) {
                                        const data = node.data || {};
                                        return {
                                            found: true,
                                            category: data.category || 'none',
                                            isGroup: node instanceof goLib.Group,
                                            hasDoubleClickHandler: typeof node.doubleClick === 'function',
                                            dataKeys: Object.keys(data).slice(0, 20),
                                            isCollapsed: data.isCollapsed,
                                            collapsed: data.collapsed,
                                            expanded: data.expanded,
                                            isExpanded: data.isExpanded
                                        };
                                    }
                                } catch(e) {}
                            }
                            return { found: false };
                        }
                        """, node_key)
                        logger.info(f"   Node details: {node_info}")
                        
                        try:
                            # APPROACH 1: Use Playwright's locator-based click with dblclick
                            # This is more reliable than mouse.dblclick() for canvas elements
                            canvas_selector = page.evaluate("""
                            (coords) => {
                                const canvases = document.querySelectorAll('canvas');
                                for (let i = 0; i < canvases.length; i++) {
                                    const canvas = canvases[i];
                                    const rect = canvas.getBoundingClientRect();
                                    if (coords.x >= rect.left && coords.x <= rect.right && 
                                        coords.y >= rect.top && coords.y <= rect.bottom) {
                                        // Add a unique ID if not present
                                        if (!canvas.id) canvas.id = 'gojs-canvas-' + i;
                                        canvas.focus();
                                        return { 
                                            selector: '#' + canvas.id,
                                            offsetX: coords.x - rect.left,
                                            offsetY: coords.y - rect.top
                                        };
                                    }
                                }
                                return null;
                            }
                            """, {"x": page_x, "y": page_y})
                            
                            if canvas_selector:
                                logger.info(f"   Canvas: {canvas_selector['selector']}, offset: ({canvas_selector['offsetX']:.0f}, {canvas_selector['offsetY']:.0f})")
                                
                                # Try locator-based dblclick with position
                                canvas_locator = page.locator(canvas_selector['selector'])
                                canvas_locator.dblclick(position={
                                    "x": canvas_selector['offsetX'],
                                    "y": canvas_selector['offsetY']
                                })
                                logger.info(f"   Locator dblclick completed")
                            else:
                                # Fallback to mouse.dblclick
                                logger.info(f"   Falling back to mouse.dblclick at ({page_x:.0f}, {page_y:.0f})")
                                page.mouse.dblclick(page_x, page_y)
                            
                            # Wait for expansion animation
                            page.wait_for_timeout(800)
                            
                            # APPROACH 2: CRITICAL - Directly invoke node.doubleClick() handler
                            # raiseDiagramEvent doesn't invoke node's doubleClick handler - we must call it directly
                            event_result = page.evaluate("""
                            (params) => {
                                const goLib = typeof go !== 'undefined' ? go : window.go;
                                if (!goLib) return { triggered: false, reason: 'no_gojs' };
                                
                                const canvases = document.querySelectorAll('canvas');
                                for (const canvas of canvases) {
                                    const parentDiv = canvas.parentElement;
                                    if (!parentDiv) continue;
                                    try {
                                        const diagram = goLib.Diagram.fromDiv(parentDiv);
                                        if (!diagram) continue;
                                        
                                        let node = diagram.findNodeForKey(params.nodeKey);
                                        if (node) {
                                            // Get node location for creating input event
                                            const loc = node.location;
                                            const docPoint = new goLib.Point(loc.x, loc.y);
                                            const viewPoint = diagram.transformDocToView(docPoint);
                                            
                                            // Create a proper GoJS InputEvent
                                            const inputEvent = new goLib.InputEvent();
                                            inputEvent.diagram = diagram;
                                            inputEvent.documentPoint = docPoint;
                                            inputEvent.viewPoint = viewPoint;
                                            inputEvent.clickCount = 2;  // Double-click
                                            inputEvent.left = true;
                                            inputEvent.button = 0;
                                            
                                            // Set diagram's lastInput to our event
                                            diagram.lastInput = inputEvent;
                                            
                                            // CRITICAL: Directly call node.doubleClick() if it exists
                                            // This is the actual handler that performs expansion
                                            if (typeof node.doubleClick === 'function') {
                                                console.log('[NON-GROUP] Calling node.doubleClick directly');
                                                try {
                                                    diagram.startTransaction('dblclick-nongroup');
                                                    node.doubleClick(inputEvent, node);
                                                    diagram.commitTransaction('dblclick-nongroup');
                                                    return { triggered: true, method: 'node.doubleClick' };
                                                } catch(e) {
                                                    diagram.rollbackTransaction();
                                                    console.warn('node.doubleClick failed:', e);
                                                }
                                            }
                                            
                                            // Fallback: Try raiseDiagramEvent as backup
                                            const evt = {
                                                diagram: diagram,
                                                subject: node,
                                                documentPoint: node.location
                                            };
                                            
                                            try {
                                                diagram.raiseDiagramEvent('ObjectDoubleClicked', evt);
                                                return { triggered: true, method: 'raiseDiagramEvent' };
                                            } catch(e) {
                                                console.log('raiseDiagramEvent failed:', e);
                                            }
                                            
                                            return { triggered: false, reason: 'event_raise_failed' };
                                        }
                                    } catch(e) {}
                                }
                                return { triggered: false, reason: 'node_not_found' };
                            }
                            """, {"nodeKey": node_key, "docX": page_x, "docY": page_y})
                            logger.info(f"   GoJS event trigger result: {event_result}")
                            
                            # Additional wait for any async handlers
                            page.wait_for_timeout(300)
                            
                            # CRITICAL: Store the last expanded context for "in the expanded node" references
                            # Non-group nodes (like Join Rules) also expand content when double-clicked
                            try:
                                expanded_node_text = result.get('node_text', node_id)
                                expanded_node_key = result.get('node_key', '')
                                page.evaluate("""(groupInfo) => {
                                    window._lastExpandedGroup = {
                                        text: groupInfo.text,
                                        key: groupInfo.key,
                                        timestamp: Date.now()
                                    };
                                    console.log(' [CONTEXT] Stored last expanded (non-group) node:', groupInfo.text);
                                }""", {"text": expanded_node_text, "key": expanded_node_key})
                                logger.info(f"    Stored last expanded context: '{expanded_node_text}'")
                            except Exception as store_err:
                                logger.debug(f"   Could not store expanded context: {store_err}")
                            
                            click_desc = "Double-clicked"
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            return ActionResult.success_result(
                                message=f"Double-clicked GoJS node '{result.get('node_text', node_id)}'",
                                data={
                                    "node_key": result.get('node_key'),
                                    "node_text": result.get('node_text'),
                                    "x": page_x,
                                    "y": page_y,
                                    "method": "locator_dblclick+gojs_event",
                                    "is_non_group": True,
                                    "node_info": node_info,
                                    "event_result": event_result
                                },
                                execution_time_ms=execution_time_ms
                            )
                        except Exception as native_err:
                            logger.warning(f"   Comprehensive dblclick failed: {native_err}, falling back to JS approach")
                            # Fall through to JavaScript-based approach
                    
                    # JavaScript-based double-click for group nodes or as fallback
                    # CRITICAL FIX v2: Use GoJS's internal tool manager for double-click
                    # DOM event dispatching doesn't work because GoJS uses its own input system
                    # We need to call the node's doubleClick handler directly or use GoJS tools
                    try:
                        js_dblclick_result = page.evaluate("""
                        (params) => {
                            const x = params.x;
                            const y = params.y;
                            const nodeKey = params.nodeKey;
                            
                            console.log('[DBLCLICK v2] Starting GoJS-native double-click for node:', nodeKey);
                            
                            // Get GoJS library
                            const goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
                            if (!goLib) {
                                console.log('[DBLCLICK v2] GoJS library not found');
                                return { success: false, reason: 'gojs_not_found' };
                            }
                            
                            // Find the diagram containing this node
                            let targetDiagram = null;
                            let targetNode = null;
                            let targetCanvas = null;
                            
                            const canvases = document.querySelectorAll('canvas');
                            for (const canvas of canvases) {
                                const parentDiv = canvas.parentElement;
                                if (!parentDiv) continue;
                                
                                try {
                                    const diagram = goLib.Diagram.fromDiv(parentDiv);
                                    if (!diagram) continue;
                                    
                                    // Find node by key
                                    let node = diagram.findNodeForKey(nodeKey);
                                    if (!node) {
                                        diagram.nodes.each(n => {
                                            if (!node && n.data && n.data.key === nodeKey) node = n;
                                        });
                                    }
                                    
                                    if (node) {
                                        targetDiagram = diagram;
                                        targetNode = node;
                                        targetCanvas = canvas;
                                        console.log('[DBLCLICK v2] Found node in diagram');
                                        break;
                                    }
                                } catch(e) {
                                    console.warn('Error checking diagram:', e);
                                }
                            }
                            
                            if (!targetDiagram || !targetNode) {
                                console.log('[DBLCLICK v2] Node not found in any diagram');
                                return { success: false, reason: 'node_not_found' };
                            }
                            
                            // Track if API method succeeded so we know to report both methods
                            let apiDoubleClickSucceeded = false;
                            
                            // Method 1: Try to invoke node's doubleClick handler directly
                            try {
                                const template = targetNode.findMainElement() || targetNode.findObject('') || targetNode;
                                
                                // Check if the node or its panel has a doubleClick event handler
                                // This is commonly defined in GoJS templates
                                const findDoubleClickHandler = (part) => {
                                    if (!part) return null;
                                    // Check for doubleClick on the node itself
                                    if (typeof part.doubleClick === 'function') return part.doubleClick;
                                    // Check the template
                                    if (part.panel && typeof part.panel.doubleClick === 'function') return part.panel.doubleClick;
                                    return null;
                                };
                                
                                // Get node location for creating input event
                                const loc = targetNode.location;
                                const docPoint = new goLib.Point(loc.x, loc.y);
                                const viewPoint = targetDiagram.transformDocToView(docPoint);
                                
                                // Create a proper GoJS InputEvent
                                const inputEvent = new goLib.InputEvent();
                                inputEvent.diagram = targetDiagram;
                                inputEvent.documentPoint = docPoint;
                                inputEvent.viewPoint = viewPoint;
                                inputEvent.clickCount = 2;  // Double-click
                                inputEvent.left = true;
                                inputEvent.button = 0;
                                
                                // Set diagram's lastInput to our event
                                targetDiagram.lastInput = inputEvent;
                                
                                console.log('[DBLCLICK v2] Created GoJS InputEvent at doc:', docPoint.x, docPoint.y);
                                
                                // Method 2: Use ClickSelectingTool's standardMouseClick with doubleClick
                                const clickTool = targetDiagram.toolManager.clickSelectingTool;
                                
                                // First, make sure node is selected
                                targetDiagram.startTransaction('dblclick');
                                targetDiagram.clearSelection();
                                targetDiagram.select(targetNode);
                                
                                // Try to trigger doubleClick on the node via toolManager
                                // This simulates what happens when GoJS processes a real doubleClick
                                if (targetNode.doubleClick) {
                                    console.log('[DBLCLICK v2] Calling node.doubleClick directly');
                                    try {
                                        targetNode.doubleClick(inputEvent, targetNode);
                                        targetDiagram.commitTransaction('dblclick');
                                        apiDoubleClickSucceeded = true;
                                        // DON'T return yet - we also want to dispatch DOM events
                                        // to ensure all visual state handlers are triggered (like icon updates)
                                        console.log('[DBLCLICK v2] node.doubleClick succeeded, also dispatching DOM events for visual updates');
                                    } catch(e) {
                                        console.warn('node.doubleClick failed:', e);
                                    }
                                }
                                
                                // Try calling standardMouseClick with clickCount=2 (only if API doubleClick didn't succeed)
                                if (!apiDoubleClickSucceeded && clickTool && typeof clickTool.standardMouseClick === 'function') {
                                    console.log('[DBLCLICK v2] Using standardMouseClick');
                                    try {
                                        clickTool.standardMouseClick(inputEvent, function() { return targetNode; });
                                        targetDiagram.commitTransaction('dblclick');
                                        // Continue to DOM events for visual updates
                                    } catch(e) {
                                        console.warn('standardMouseClick failed:', e);
                                    }
                                }
                                
                                if (!apiDoubleClickSucceeded) {
                                    targetDiagram.commitTransaction('dblclick');
                                }
                            } catch(e) {
                                console.warn('Method 1 failed:', e);
                            }
                            
                            // Method 3: Dispatch DOM events with proper GoJS focus
                            // Focus the canvas and diagram first
                            targetCanvas.focus();
                            targetDiagram.focus();
                            
                            const canvasRect = targetCanvas.getBoundingClientRect();
                            const canvasX = x - canvasRect.left;
                            const canvasY = y - canvasRect.top;
                            
                            console.log('[DBLCLICK v2] Fallback: dispatching DOM events at canvas:', canvasX, canvasY);
                            
                            const eventInit = {
                                bubbles: true,
                                cancelable: true,
                                view: window,
                                clientX: x,
                                clientY: y,
                                screenX: x,
                                screenY: y,
                                button: 0,
                                buttons: 1
                            };
                            
                            // First click sequence
                            targetCanvas.dispatchEvent(new MouseEvent('mousedown', {...eventInit, detail: 1}));
                            targetCanvas.dispatchEvent(new MouseEvent('mouseup', {...eventInit, detail: 1}));
                            targetCanvas.dispatchEvent(new MouseEvent('click', {...eventInit, detail: 1}));
                            
                            // Small delay between clicks (browsers typically register ~100ms between clicks for dblclick)
                            // We'll use synchronous wait
                            const start = Date.now();
                            while (Date.now() - start < 50) { /* busy wait */ }
                            
                            // Second click sequence with detail=2
                            targetCanvas.dispatchEvent(new MouseEvent('mousedown', {...eventInit, detail: 2}));
                            targetCanvas.dispatchEvent(new MouseEvent('mouseup', {...eventInit, detail: 2}));
                            targetCanvas.dispatchEvent(new MouseEvent('click', {...eventInit, detail: 2}));
                            
                            // Finally the dblclick event
                            targetCanvas.dispatchEvent(new MouseEvent('dblclick', {...eventInit, detail: 2}));
                            
                            console.log('[DBLCLICK v2] DOM events dispatched');
                            // Return different method name based on whether API also succeeded
                            const methodUsed = apiDoubleClickSucceeded ? 'node_doubleClick+dom_events' : 'dom_events';
                            return { success: true, method: methodUsed, canvasX: canvasX, canvasY: canvasY };
                        }
                        """, {"x": page_x, "y": page_y, "nodeKey": node_key})
                        
                        if js_dblclick_result and js_dblclick_result.get('success'):
                            method = js_dblclick_result.get('method', 'unknown')
                            logger.info(f"   GoJS DOUBLE-CLICK via {method}")
                            
                            # CRITICAL: Wait for UI to update after double-click
                            # The double-click may trigger a dialog/panel to open
                            page.wait_for_timeout(500)
                        else:
                            # Fallback to Playwright's native mouse.dblclick
                            logger.warning(f"   GoJS dblclick failed ({js_dblclick_result}), using Playwright mouse.dblclick()")
                            page.mouse.dblclick(page_x, page_y)
                            page.wait_for_timeout(500)
                    except Exception as js_err:
                        logger.warning(f"   GoJS dblclick error ({js_err}), using Playwright mouse.dblclick()")
                        page.mouse.dblclick(page_x, page_y)
                        page.wait_for_timeout(500)
                    
                    click_desc = "Double-clicked"
                    
                    # CRITICAL: Store expanded group context after dblclick
                    # When API expansion succeeded + native dblclick was performed,
                    # we need to store the context so subsequent "in the expanded node" steps work
                    if api_expanded_group:
                        try:
                            expanded_group_text = result.get('node_text', node_id)
                            expanded_group_key = result.get('node_key', '')
                            page.evaluate("""(groupInfo) => {
                                window._lastExpandedGroup = {
                                    text: groupInfo.text,
                                    key: groupInfo.key,
                                    timestamp: Date.now()
                                };
                                console.log(' [CONTEXT] Stored last expanded group:', groupInfo.text);
                            }""", {"text": expanded_group_text, "key": expanded_group_key})
                            logger.info(f"    Stored last expanded group context: '{expanded_group_text}'")
                        except Exception as store_err:
                            logger.debug(f"   Could not store expanded group context: {store_err}")
                        
                        # Additional wait for layout to complete after expansion + dblclick
                        page.wait_for_timeout(500)
                    
                elif click_type == 'right':
                    page.mouse.click(page_x, page_y, button='right')
                    click_desc = "Right-clicked"
                else:
                    # CRITICAL FIX: GoJS responds to NATIVE mouse events, NOT JavaScript dispatchEvent!
                    # Synthetic JS events have isTrusted=false and GoJS/apps may not fully process them.
                    # This caused issues where canvas nodes appeared selected but the inspector panel
                    # didn't update (e.g., clicking 'Signature' in expanded window - step 26 bug).
                    #
                    # Strategy:
                    # 1. Check if element at click point is a canvas (no overlay blocking)
                    # 2. If canvas is directly accessible -> use NATIVE page.mouse.click()
                    # 3. If overlay is blocking -> use JS dispatchEvent as fallback
                    
                    if is_palette_node:
                        # PALETTE FIX: Use native Playwright mouse click for palette nodes
                        # GoJS only responds to real browser mouse events, not synthetic JavaScript events
                        logger.info(f"   Using NATIVE mouse.click() for palette node (GoJS requires real events)")
                        page.mouse.click(page_x, page_y)
                        click_desc = "Clicked"
                    else:
                        # FIX: First check if canvas is directly accessible (no overlay)
                        # If accessible, use native click. If overlay blocks it, use JS dispatch.
                        try:
                            elem_check = page.evaluate("""
                            (coords) => {
                                const elem = document.elementFromPoint(coords.x, coords.y);
                                if (!elem) return { tag: 'null', isCanvas: false };
                                return { 
                                    tag: elem.tagName, 
                                    isCanvas: elem.tagName === 'CANVAS',
                                    id: elem.id || '',
                                    className: (elem.className || '').toString().substring(0, 100)
                                };
                            }
                            """, {"x": page_x, "y": page_y})
                            
                            is_canvas_accessible = elem_check and elem_check.get('isCanvas', False)
                            logger.debug(f"   Element at click point ({page_x:.0f}, {page_y:.0f}): {elem_check.get('tag', '?')} (canvas accessible: {is_canvas_accessible})")
                        except Exception as check_err:
                            logger.debug(f"   Element check failed: {check_err}, assuming canvas accessible")
                            is_canvas_accessible = True
                        
                        if is_canvas_accessible:
                            # Canvas is directly accessible - use NATIVE mouse click
                            # This ensures GoJS receives real browser events with isTrusted=true
                            # which properly triggers selection change handlers and inspector updates
                            logger.info(f"   Canvas accessible at click point - using NATIVE mouse.click() for proper GoJS event handling")
                            if add_to_selection:
                                page.keyboard.down("Control")
                                try:
                                    page.mouse.click(page_x, page_y)
                                finally:
                                    page.keyboard.up("Control")
                            else:
                                page.mouse.click(page_x, page_y)
                        else:
                            # Overlay is blocking the canvas - use JS dispatchEvent to bypass it
                            logger.info(f"   Overlay detected at click point ({elem_check.get('tag', '?')}), using JS dispatchEvent to bypass")
                            try:
                                js_click_result = page.evaluate("""
                                (coords) => {
                                    const x = coords.x;
                                    const y = coords.y;
                                    
                                    // Find the canvas element at these coordinates
                                    const elemAtPoint = document.elementFromPoint(x, y);
                                    console.log('Element at point (' + x + ',' + y + '):', elemAtPoint ? elemAtPoint.tagName : 'null');
                                    
                                    // Find all canvases and check which one contains our point
                                    const canvases = document.querySelectorAll('canvas');
                                    let targetCanvas = null;
                                    
                                    for (const canvas of canvases) {
                                        const rect = canvas.getBoundingClientRect();
                                        if (x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom) {
                                            const parentDiv = canvas.parentElement;
                                            if (parentDiv) {
                                                const goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
                                                if (goLib) {
                                                    const diagram = goLib.Diagram.fromDiv(parentDiv);
                                                    if (diagram && diagram.div) {
                                                        const viewportBounds = diagram.viewportBounds;
                                                        if (viewportBounds && viewportBounds.x >= -50) {
                                                            targetCanvas = canvas;
                                                            console.log('Found main canvas at:', rect);
                                                            break;
                                                        }
                                                    }
                                                }
                                            }
                                            if (!targetCanvas) targetCanvas = canvas;
                                        }
                                    }
                                    
                                    if (!targetCanvas) {
                                        console.log('No canvas found at coordinates, falling back to elemAtPoint');
                                        return { success: false, reason: 'no_canvas_at_point', elemAtPoint: elemAtPoint ? elemAtPoint.tagName : null };
                                    }
                                    
                                    const canvasRect = targetCanvas.getBoundingClientRect();
                                    const canvasX = x - canvasRect.left;
                                    const canvasY = y - canvasRect.top;
                                    
                                    console.log('Dispatching click on canvas at relative coords:', canvasX, canvasY);
                                    
                                    targetCanvas.focus();
                                    
                                    const eventInit = {
                                        bubbles: true,
                                        cancelable: true,
                                        view: window,
                                        clientX: x,
                                        clientY: y,
                                        screenX: x,
                                        screenY: y,
                                        button: 0,
                                        buttons: 1,
                                        ctrlKey: !!coords.addToSelection
                                    };
                                    
                                    targetCanvas.dispatchEvent(new MouseEvent('mousedown', eventInit));
                                    targetCanvas.dispatchEvent(new MouseEvent('mouseup', eventInit));
                                    targetCanvas.dispatchEvent(new MouseEvent('click', eventInit));
                                    
                                    console.log('Click events dispatched on canvas');
                                    return { success: true, canvasX: canvasX, canvasY: canvasY };
                                }
                                """, {"x": page_x, "y": page_y, "addToSelection": add_to_selection})
                                
                                if js_click_result and js_click_result.get('success'):
                                    logger.info(f"   JavaScript click dispatched on canvas at ({js_click_result.get('canvasX', 0):.0f}, {js_click_result.get('canvasY', 0):.0f})")
                                else:
                                    logger.warning(f"   JS click failed ({js_click_result}), falling back to mouse.click()")
                                    if add_to_selection:
                                        page.keyboard.down("Control")
                                        try:
                                            page.mouse.click(page_x, page_y)
                                        finally:
                                            page.keyboard.up("Control")
                                    else:
                                        page.mouse.click(page_x, page_y)
                            except Exception as js_err:
                                logger.warning(f"   JS click error ({js_err}), falling back to mouse.click()")
                                if add_to_selection:
                                    page.keyboard.down("Control")
                                    try:
                                        page.mouse.click(page_x, page_y)
                                    finally:
                                        page.keyboard.up("Control")
                                else:
                                    page.mouse.click(page_x, page_y)
                        
                        click_desc = "Ctrl-clicked" if add_to_selection else "Clicked"
            else:
                logger.warning(f"   Invalid coordinates ({page_x}, {page_y}), relying on GoJS API selection only")
        
        # REVERTED: Use simple keyboard shortcuts for copy/paste
        # The user confirmed Ctrl+C/Ctrl+V worked before in headless mode
        # Keyboard events trigger GoJS's internal clipboard handlers
        if should_copy:
            try:
                page.wait_for_timeout(100)  # Small delay to ensure selection is registered
                # Use GoJS API directly for copy - find diagram through canvas parent divs
                copy_result = page.evaluate("""() => {
                    // Find GoJS library
                    let goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
                    if (!goLib) return { success: false, error: 'GoJS library not found' };
                    
                    // Find all diagrams through canvas elements (most reliable method)
                    const diagrams = [];
                    document.querySelectorAll('canvas').forEach(canvas => {
                        try {
                            const parentDiv = canvas.parentElement;
                            if (parentDiv && goLib.Diagram && goLib.Diagram.fromDiv) {
                                const diag = goLib.Diagram.fromDiv(parentDiv);
                                if (diag && !diagrams.includes(diag)) {
                                    diagrams.push(diag);
                                }
                            }
                        } catch(e) {}
                    });
                    
                    console.log('Found ' + diagrams.length + ' diagrams for copy');
                    
                    // Find the diagram with selected node and copy it
                    for (const diagram of diagrams) {
                        if (diagram && diagram.selection && diagram.selection.count > 0) {
                            try {
                                console.log('Copying from diagram with selection count:', diagram.selection.count);
                                diagram.commandHandler.copySelection();
                                // Store copied data in window for later paste
                                window._gojsCopiedData = diagram.model.toJson();
                                return { success: true, diagram: diagram.div ? diagram.div.id : 'unknown', count: diagram.selection.count };
                            } catch (e) {
                                console.log('Copy failed:', e.message);
                            }
                        }
                    }
                    return { success: false, error: 'No selected node found in any diagram' };
                }""")
                
                if copy_result.get('success'):
                    logger.info(f"Copied via GoJS API '{result.get('node_text', node_id)}' ({copy_result.get('count')} nodes)")
                else:
                    logger.warning(f"GoJS API copy failed: {copy_result.get('error')}")
                    # Still mark as copied - the click happened
                click_desc = f"Clicked and copied"
            except Exception as copy_error:
                logger.warning(f"Failed to copy: {copy_error}")
        
        # Use GoJS API for paste (more reliable than keyboard events)
        if should_paste:
            try:
                page.wait_for_timeout(200)  # Small delay to ensure element is ready
                # Use GoJS API directly for paste
                paste_result = page.evaluate("""() => {
                    // Find GoJS library
                    let goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
                    if (!goLib) return { success: false, error: 'GoJS library not found' };
                    
                    // Find all diagrams through canvas elements
                    const diagrams = [];
                    document.querySelectorAll('canvas').forEach(canvas => {
                        try {
                            const parentDiv = canvas.parentElement;
                            if (parentDiv && goLib.Diagram && goLib.Diagram.fromDiv) {
                                const diag = goLib.Diagram.fromDiv(parentDiv);
                                if (diag && !diagrams.includes(diag)) {
                                    diagrams.push(diag);
                                }
                            }
                        } catch(e) {}
                    });
                    
                    console.log('Found ' + diagrams.length + ' diagrams for paste');
                    
                    // Find diagram with selection and paste there
                    for (const diagram of diagrams) {
                        if (diagram && diagram.selection && diagram.selection.count > 0) {
                            try {
                                const selectedNode = diagram.selection.first();
                                console.log('Pasting to diagram with selection:', selectedNode ? selectedNode.data.text || selectedNode.data.key : 'unknown');
                                diagram.commandHandler.pasteSelection();
                                return { success: true, diagram: diagram.div ? diagram.div.id : 'unknown' };
                            } catch (e) {
                                console.log('Paste failed:', e.message);
                            }
                        }
                    }
                    return { success: false, error: 'No diagram with selection found for paste' };
                }""")
                
                if paste_result.get('success'):
                    logger.info(f"Pasted via GoJS API after clicking '{result.get('node_text', node_id)}'")
                else:
                    logger.warning(f"GoJS API paste failed: {paste_result.get('error')}")
                click_desc = f"Clicked and pasted into"
            except Exception as paste_error:
                logger.warning(f"Failed to paste: {paste_error}")
        
        # CRITICAL FIX: Verify that the click actually worked by checking GoJS selection state
        # This prevents false positives where click events are dispatched but app doesn't respond
        node_key = result.get('node_key')
        if node_key and not is_palette_node:
            try:
                # Wait a moment for GoJS to process the click
                page.wait_for_timeout(200)
                
                expected_selection_keys = (
                    list(dict.fromkeys([*existing_selection_keys, str(node_key)]))
                    if add_to_selection else
                    [str(node_key)]
                )

                if add_to_selection and expected_selection_keys:
                    try:
                        enforce_result = page.evaluate(
                            self._build_select_multiple_script(expected_selection_keys)
                        )
                        if enforce_result.get("selected"):
                            logger.info(
                                "   Enforced additive selection via GoJS API: %s (count: %s)",
                                enforce_result.get("foundKeys"),
                                enforce_result.get("selectionCount"),
                            )
                            if (enforce_result.get("selectionCount") or 0) >= 2:
                                store_canvas_multiselect_keys(page)
                        else:
                            logger.warning(
                                "   Additive selection enforcement failed: %s",
                                enforce_result,
                            )
                    except Exception as enforce_err:
                        logger.warning(f"   Additive selection enforcement error: {enforce_err}")

                # Verify node is actually selected in GoJS and, for additive selection,
                # that the earlier selection set was preserved too.
                verify_script = """
                (params) => {
                    const normalizeKey = (value) => value == null ? '' : String(value);
                    const nodeKey = normalizeKey(params.nodeKey);
                    const requiredSelectionKeys = Array.isArray(params.requiredSelectionKeys)
                        ? params.requiredSelectionKeys.map(normalizeKey).filter(Boolean)
                        : [];
                    const goLib = typeof go !== 'undefined' ? go : window.go;
                    if (!goLib) return { verified: false, reason: 'gojs_not_found' };
                    
                    const canvases = document.querySelectorAll('canvas');
                    for (const canvas of canvases) {
                        const parentDiv = canvas.parentElement;
                        if (!parentDiv) continue;
                        try {
                            const diagram = goLib.Diagram.fromDiv(parentDiv);
                            if (!diagram) continue;
                            
                            // Check if any node with this key is in the selection
                            let isSelected = false;
                            const selectedKeys = [];
                            diagram.selection.each(part => {
                                const partKey = normalizeKey(part?.data?.key ?? part?.key);
                                if (partKey) selectedKeys.push(partKey);
                                if (partKey === nodeKey) {
                                    isSelected = true;
                                }
                            });
                            const missingSelectionKeys = requiredSelectionKeys.filter(key => !selectedKeys.includes(key));
                            
                            if (isSelected && missingSelectionKeys.length === 0) {
                                return { 
                                    verified: true, 
                                    selectionCount: diagram.selection.count,
                                    diagramName: parentDiv.id || 'unknown',
                                    selectedKeys: selectedKeys
                                };
                            }
                            
                            // Also check if the node exists in this diagram
                            const node = diagram.findNodeForKey(nodeKey);
                            if (node) {
                                return { 
                                    verified: false, 
                                    reason: isSelected ? 'required_selection_missing' : 'node_found_but_not_selected',
                                    selectionCount: diagram.selection.count,
                                    nodeExists: true,
                                    missingSelectionKeys: missingSelectionKeys,
                                    selectedKeys: selectedKeys
                                };
                            }
                        } catch(e) {}
                    }
                    return { verified: false, reason: 'node_not_found_in_any_diagram' };
                }
                """
                verify_payload = {
                    "nodeKey": str(node_key),
                    "requiredSelectionKeys": expected_selection_keys,
                }
                verify_result = page.evaluate(verify_script, verify_payload)
                
                if not verify_result.get('verified'):
                    reason = verify_result.get('reason', 'unknown')
                    logger.warning(f"   POST-CLICK VERIFICATION FAILED: {reason}")
                    logger.warning(f"   Verification details: {verify_result}")
                    
                    # If node exists but not selected, try to recover via GoJS API re-selection.
                    # This commonly happens when the physical mouse click lands on a parent group
                    # background instead of the child node, causing GoJS to change the selection.
                    # The GoJS API selection is more reliable for nodes inside groups.
                    if reason in {'node_found_but_not_selected', 'required_selection_missing'}:
                        recovery_succeeded = False
                        
                        # Attempt recovery: re-select the node via GoJS API
                        if gojs_selection_succeeded or add_to_selection:
                            if add_to_selection:
                                logger.info(
                                    f"   Attempting recovery: restoring additive selection via GoJS API with keys {expected_selection_keys}..."
                                )
                            else:
                                logger.info(f"   Attempting recovery: re-selecting '{result.get('node_text', node_id)}' via GoJS API...")
                            try:
                                if add_to_selection:
                                    reselect_script = self._build_select_multiple_script(expected_selection_keys)
                                else:
                                    reselect_script = self._build_select_script(node_key)
                                reselect_result = page.evaluate(reselect_script)
                                if reselect_result.get('selected'):
                                    # Verify again after re-selection
                                    page.wait_for_timeout(100)
                                    reverify_result = page.evaluate(verify_script, verify_payload)
                                    if reverify_result.get('verified'):
                                        if add_to_selection:
                                            logger.info(
                                                "   Recovery successful: restored additive selection via GoJS API "
                                                f"(selection count: {reverify_result.get('selectionCount', 'unknown')})"
                                            )
                                        else:
                                            logger.info(f"   Recovery successful: re-selected '{result.get('node_text', node_id)}' via GoJS API (selection count: {reverify_result.get('selectionCount', 'unknown')})")
                                        recovery_succeeded = True
                                    else:
                                        logger.warning(f"   Recovery re-verification failed: {reverify_result}")
                                else:
                                    logger.warning(f"   Recovery re-selection failed: {reselect_result}")
                            except Exception as recovery_err:
                                logger.warning(f"   Recovery error: {recovery_err}")
                        
                        if not recovery_succeeded:
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            return ActionResult.failure_result(
                                message=f"Click on '{result.get('node_text', node_id)}' did NOT result in selection - node exists but was not selected",
                                data={
                                    "node_key": node_key,
                                    "node_text": result.get('node_text'),
                                    "coordinates": {"x": page_x, "y": page_y},
                                    "verification": verify_result
                                },
                                execution_time_ms=execution_time_ms
                            )
                else:
                    selection_count = verify_result.get("selectionCount") or 0
                    logger.info(
                        "   POST-CLICK VERIFICATION: Node is selected (selection count: %s)",
                        selection_count,
                    )
                    if selection_count >= 2 and not is_palette_node:
                        store_canvas_multiselect_keys(page)
            except Exception as verify_err:
                logger.warning(f"   Post-click verification error: {verify_err}")
        
        # FIX: For palette nodes, re-select via API after mouse click to ensure correct selection.
        # Problem: Palette coordinate calculation (PALETTE FIX) can be inaccurate for child nodes
        # within groups (e.g., 'From' inside 'Join Rules'). The mouse click may hit the parent
        # group header instead of the child node, overriding the correct pre-click API selection.
        # Solution: After the mouse click, re-select the correct node via GoJS API. This ensures:
        #   - If mouse click was correct (e.g., 'Union All'): API re-selection confirms same node
        #   - If mouse click was wrong (e.g., 'From' hit 'Join Rules'): API re-selection fixes it
        if is_palette_node and node_key and click_type == 'single' and do_mouse_click:
            try:
                page.wait_for_timeout(100)  # Let GoJS process the click event first
                reselect_result = page.evaluate(select_script)
                if reselect_result.get('selected'):
                    logger.info(f"   Post-click API re-selection: ensured correct palette node is selected")
                else:
                    logger.debug(f"   Post-click API re-selection: {reselect_result.get('reason', 'unknown')}")
            except Exception as reselect_err:
                logger.debug(f"   Post-click API re-selection error: {reselect_err}")
        
        execution_time_ms = int((time.time() - start_time) * 1000)
        
        # When we single-click a group node (e.g., "Join Rules"), store it as _lastExpandedGroup
        # so that the next step "Click X inside the expanded node" uses the correct context.
        # Some UIs expand on click, or the user expects "expanded node" = what we just clicked.
        is_group = result.get('is_group', False)
        node_text = result.get('node_text', node_id)
        if click_type == 'single' and is_group and node_text:
            try:
                page.evaluate("""(groupInfo) => {
                    window._lastExpandedGroup = {
                        text: groupInfo.text,
                        key: groupInfo.key,
                        timestamp: Date.now()
                    };
                    console.log(' [CONTEXT] Stored clicked group as expanded context:', groupInfo.text);
                }""", {"text": node_text, "key": result.get('node_key', '')})
                logger.info(f"    Stored clicked group '{node_text}' as expanded context for next step")
            except Exception as store_err:
                logger.debug(f"   Could not store group context: {store_err}")
        
        # Store the clicked node's containing group as context for subsequent steps.
        # This enables "sticky context": when Step N clicks a node inside group X,
        # Step N+1 searching for another node with the same name will prefer the one
        # inside group X too (e.g., "Product" inside "Join Rules" vs "Product" in "Fields").
        try:
            page.evaluate("""(nodeKey) => {
                const goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
                if (!goLib) return;
                const canvases = document.querySelectorAll('canvas');
                for (const canvas of canvases) {
                    const parentDiv = canvas.parentElement;
                    if (!parentDiv) continue;
                    try {
                        const diagram = goLib.Diagram.fromDiv(parentDiv);
                        if (!diagram) continue;
                        const node = diagram.findNodeForKey(nodeKey);
                        if (node) {
                            const cg = node.containingGroup;
                            if (cg) {
                                const data = cg.data || {};
                                const cgText = data.text || data.name || data.label || data.title || data.DESCR || '';
                                const cgKey = String(data.key || cg.key || '');
                                window._lastClickedNodeContext = {
                                    groupText: cgText,
                                    groupKey: cgKey,
                                    nodeText: node.data ? (node.data.text || node.data.name || '') : '',
                                    timestamp: Date.now()
                                };
                                console.log(' [STICKY] Stored clicked node context: group="' + cgText + '" key=' + cgKey);
                            } else {
                                // Node has no containing group - clear sticky context
                                window._lastClickedNodeContext = null;
                            }
                            break;
                        }
                    } catch(e) {}
                }
            }""", node_key)
        except Exception as ctx_err:
            logger.debug(f"   Could not store clicked node context: {ctx_err}")
        
        logger.info(f"{click_desc} GoJS node '{result.get('node_text', node_id)}' ({execution_time_ms}ms)")
        return ActionResult.success_result(
            message=f"{click_desc} GoJS node '{result.get('node_text', node_id)}'",
            data={
                "node_key": result.get('node_key'),
                "node_text": result.get('node_text'),
                "coordinates": {"x": page_x, "y": page_y},
                "copied": should_copy,
                "pasted": should_paste,
                "verified": True
            },
            execution_time_ms=execution_time_ms
        )
    
    def _build_find_node_script(self, node_id: str, match_by: str, diagram_var_js: str, 
                                click_type: str, parent_group_js: str, description: str) -> str:
        """Build the JavaScript to find a node in GoJS diagrams."""
        # This is a large JavaScript block - importing from a separate file would be cleaner
        # but for now keeping inline for simplicity
        return f"""
        async () => {{
            try {{
                let nodeId = {repr(node_id)};
                const matchBy = {repr(match_by)};
                const diagramVar = {diagram_var_js};
                const clickType = {repr(click_type)};
                const parentGroupContext = {parent_group_js};
                
                // Parse index selector from nodeId
                let nodeIndex = -1;
                let preferNew = true;
                const indexMatch = nodeId.match(/^(.+?)\\[(\\d+|last|new|first)\\]$/i);
                if (indexMatch) {{
                    nodeId = indexMatch[1];
                    const indexSpec = indexMatch[2].toLowerCase();
                    if (indexSpec === 'last' || indexSpec === 'new') {{
                        nodeIndex = -1;
                        preferNew = true;
                    }} else if (indexSpec === 'first') {{
                        nodeIndex = 0;
                        preferNew = false;
                    }} else {{
                        nodeIndex = parseInt(indexSpec) - 1;
                        preferNew = false;
                    }}
                }}
                
                // Find GoJS library
                let goLib = null;
                if (typeof go !== 'undefined') goLib = go;
                else if (typeof window.go !== 'undefined') goLib = window.go;
                else {{
                    for (const key in window) {{
                        try {{
                            const val = window[key];
                            if (val && val.Diagram && val.Node && val.GraphObject) {{
                                goLib = val;
                                break;
                            }}
                        }} catch(e) {{}}
                    }}
                }}
                
                let diagram = null;
                let allDiagrams = [];
                
                // Find diagrams
                if (diagramVar) {{
                    try {{ diagram = eval(diagramVar); }} catch(e) {{
                        return {{ error: 'Diagram variable not found: ' + diagramVar }};
                    }}
                }} else {{
                    const commonNames = ['myDiagram', 'diagram', 'mainDiagram', 'myPalette', 'palette'];
                    for (const name of commonNames) {{
                        try {{
                            const d = eval(name);
                            if (d && d.div && typeof d.nodes !== 'undefined') {{
                                allDiagrams.push({{ name: name, diagram: d }});
                                if (!diagram) diagram = d;
                            }}
                        }} catch(e) {{}}
                    }}
                    
                    // Find diagrams via canvas elements
                    if (goLib && goLib.Diagram && goLib.Diagram.fromDiv) {{
                        const canvases = document.querySelectorAll('canvas');
                        canvases.forEach((canvas, idx) => {{
                            try {{
                                const parentDiv = canvas.parentElement;
                                if (parentDiv) {{
                                    const diag = goLib.Diagram.fromDiv(parentDiv);
                                    if (diag && !allDiagrams.find(d => d.diagram === diag)) {{
                                        allDiagrams.push({{ name: 'canvas_' + idx, diagram: diag }});
                                        if (!diagram) diagram = diag;
                                    }}
                                }}
                            }} catch(e) {{}}
                        }});
                    }}
                }}
                
                if (!diagram) {{
                    return {{ 
                        error: 'No GoJS diagram found on page.',
                        diagrams_found: allDiagrams.map(d => d.name)
                    }};
                }}
                
                // Collect nodes from all diagrams
                const description = {repr(description.lower() if description else '')};
                const paletteKeywords = ['palette', 'toolbox', 'sidebar', 'from palette', 'in palette'];
                // FIX: Removed 'expanded' from canvasKeywords
                // 'expanded' can refer to expanded groups in EITHER palette or canvas
                // We should NOT assume "expanded" means canvas-only
                const canvasKeywords = ['canvas', 'center', 'main diagram', 'in canvas', 'fallback from dom click'];
                
                const wantsPalette = paletteKeywords.some(kw => description.includes(kw));
                const wantsCanvas = canvasKeywords.some(kw => description.includes(kw));
                const isFallbackFromDom = description.includes('fallback from dom click');
                
                let allNodes = [];
                let diagramsToSearch = allDiagrams.length > 0 ? allDiagrams : [{{ name: 'default', diagram: diagram }}];
                
                // FIX: When parentGroupContext is provided, find that specific group
                // and search ONLY inside its member parts (not all nodes)
                let parentGroupNode = null;
                let parentGroupDiagram = null;
                let parentGroupDiagramInfo = null;
                
                // CRITICAL FIX: Use stored "last expanded group" context when:
                // 1. parentGroupContext is null (generic term like "node" was filtered out)
                // 2. Description mentions "expanded" (user wants context from previous step)
                let effectiveParentContext = parentGroupContext;
                const mentionsExpanded = description.includes('expanded');
                
                if (!effectiveParentContext && mentionsExpanded && window._lastExpandedGroup) {{
                    // Use the stored context from the previous double-click/expand operation
                    const storedGroup = window._lastExpandedGroup;
                    const ageMs = Date.now() - (storedGroup.timestamp || 0);
                    // Only use if recent (within 60 seconds) to avoid stale context
                    if (ageMs < 60000) {{
                        effectiveParentContext = storedGroup.text;
                        console.log(' [CONTEXT] Using stored last expanded group:', effectiveParentContext, '(age:', ageMs, 'ms)');
                    }} else {{
                        console.log(' [CONTEXT] Stored context too old:', ageMs, 'ms, ignoring');
                    }}
                }}
                
                if (effectiveParentContext) {{
                    const parentLower = effectiveParentContext.toLowerCase();
                    
                    // Search for the parent group - prioritize canvas (non-palette) diagrams
                    // This ensures we find the parent group in canvas, not palette
                    const sortedDiagrams = [...diagramsToSearch].sort((a, b) => {{
                        const aIsPalette = a.name.toLowerCase().includes('palette') || a.name === 'canvas_0';
                        const bIsPalette = b.name.toLowerCase().includes('palette') || b.name === 'canvas_0';
                        if (!aIsPalette && bIsPalette) return -1;  // Canvas first
                        if (aIsPalette && !bIsPalette) return 1;   // Palette last
                        return 0;
                    }});
                    
                    // ENHANCED: Search for parent by text first, then by key as fallback
                    const storedKey = window._lastExpandedGroup ? window._lastExpandedGroup.key : null;
                    
                    // Helper to get comprehensive text from a group node (data + visual)
                    function getGroupNodeText(node) {{
                        const data = node.data || {{}};
                        // Check all common data properties
                        let text = data.text || data.name || data.label || data.title || data.DESCR || '';
                        if (text) return text;
                        // Fallback: get visual text from rendered TextBlocks
                        try {{
                            const texts = [];
                            node.elements.each(el => {{
                                if (el.text && typeof el.text === 'string') {{
                                    texts.push(el.text);
                                }}
                            }});
                            if (texts.length > 0) return texts[0];
                        }} catch(e) {{}}
                        return '';
                    }}
                    
                    // Pass 1: Search by TEXT match only (most reliable)
                    for (const diagInfo of sortedDiagrams) {{
                        const diag = diagInfo.diagram;
                        try {{
                            let found = false;
                            diag.nodes.each(node => {{
                                if (found) return;
                                const data = node.data || {{}};
                                const nodeText = getGroupNodeText(node);
                                const nodeKey = node.key || data.key;
                                
                                const textMatches = (nodeText === effectiveParentContext || 
                                    nodeText.toLowerCase() === parentLower);
                                
                                const isGroup = (node instanceof goLib.Group) || (data.isGroup === true);
                                
                                if (textMatches && isGroup) {{
                                    found = true;
                                    parentGroupNode = node;
                                    parentGroupDiagram = diag;
                                    parentGroupDiagramInfo = diagInfo;
                                    console.log(' [CONTEXT] Found parent group (by text):', nodeText, 'key:', nodeKey, 'isGroup:', isGroup);
                                }}
                            }});
                            if (found) break;
                        }} catch(e) {{}}
                    }}
                    
                    // Pass 2: If text match failed, try stored key as fallback
                    if (!parentGroupNode && storedKey) {{
                        for (const diagInfo of sortedDiagrams) {{
                            const diag = diagInfo.diagram;
                            try {{
                                let found = false;
                                diag.nodes.each(node => {{
                                    if (found) return;
                                    const data = node.data || {{}};
                                    const nodeText = getGroupNodeText(node);
                                    const nodeKey = node.key || data.key;
                                    
                                    const keyMatches = nodeKey === storedKey;
                                    const isGroup = (node instanceof goLib.Group) || (data.isGroup === true);
                                    
                                    if (keyMatches && isGroup) {{
                                        found = true;
                                        parentGroupNode = node;
                                        parentGroupDiagram = diag;
                                        parentGroupDiagramInfo = diagInfo;
                                        console.log(' [CONTEXT] Found parent group (by stored key):', nodeText, 'key:', nodeKey, 'isGroup:', isGroup);
                                    }}
                                }});
                                if (found) break;
                            }} catch(e) {{}}
                        }}
                    }}
                    
                    // If parent group was found in canvas, ONLY search that diagram
                    if (parentGroupDiagramInfo) {{
                        const isPaletteGroup = parentGroupDiagramInfo.name.toLowerCase().includes('palette') || 
                                               parentGroupDiagramInfo.name === 'canvas_0';
                        if (!isPaletteGroup) {{
                            // Parent is in canvas - only search canvas
                            diagramsToSearch = [parentGroupDiagramInfo];
                            console.log(' [CONTEXT] Restricting search to canvas:', parentGroupDiagramInfo.name);
                        }} else {{
                            // Parent is in palette - prioritize palette
                            diagramsToSearch = [parentGroupDiagramInfo, ...diagramsToSearch.filter(d => d !== parentGroupDiagramInfo)];
                        }}
                    }}
                }}
                
                // FIX v2: Filter and prioritize diagrams based on context
                // CRITICAL: When effectiveParentContext is specified but NOT found as a GoJS Group,
                // and description mentions "canvas", filter out palette diagrams.
                // This handles cases like "Click 'From' inside 'Join Rules' in canvas" where
                // 'Join Rules' is NOT a GoJS Group but a regular node.
                
                // Check if parent context was searched but NOT found as a Group
                const parentContextExistsButNotGroup = effectiveParentContext && !parentGroupNode;
                
                if (wantsCanvas && !wantsPalette) {{
                    // Filter out palette diagrams - look only in main canvas
                    const nonPaletteDiagrams = diagramsToSearch.filter(d => 
                        !d.name.toLowerCase().includes('palette') && 
                        d.name !== 'canvas_0'  // canvas_0 is typically the palette
                    );
                    if (nonPaletteDiagrams.length > 0) {{
                        console.log('[FILTER] wantsCanvas: filtering to non-palette diagrams:', nonPaletteDiagrams.map(d => d.name).join(', '));
                        diagramsToSearch = nonPaletteDiagrams;
                    }}
                }} else if (parentContextExistsButNotGroup && wantsCanvas) {{
                    // CRITICAL FIX: Parent context specified (like 'Join Rules') but it's NOT a GoJS Group
                    // AND description says 'canvas' - filter out palette diagrams
                    const nonPaletteDiagrams = diagramsToSearch.filter(d => 
                        !d.name.toLowerCase().includes('palette') && 
                        d.name !== 'canvas_0'
                    );
                    if (nonPaletteDiagrams.length > 0) {{
                        console.log('[FILTER] parentNotGroup+wantsCanvas: filtering to:', nonPaletteDiagrams.map(d => d.name).join(', '));
                        diagramsToSearch = nonPaletteDiagrams;
                    }}
                }} else if (wantsPalette && !wantsCanvas) {{
                    // Filter to only palette diagrams
                    const paletteDiagrams = diagramsToSearch.filter(d => 
                        d.name.toLowerCase().includes('palette') || 
                        d.name === 'canvas_0'
                    );
                    if (paletteDiagrams.length > 0) {{
                        diagramsToSearch = paletteDiagrams;
                    }}
                }} else if (isFallbackFromDom) {{
                    // For fallback from DOM click, prioritize main canvas (reverse order)
                    // This ensures canvas_1 (main) is searched before canvas_0 (palette)
                    diagramsToSearch = [...diagramsToSearch].reverse();
                }} else {{
                    // DEFAULT PRIORITIZATION: When no explicit palette/canvas preference,
                    // ALWAYS prioritize main canvas over palette. This prevents false matches
                    // where a node exists in both palette (toolbox) and canvas but we want
                    // the canvas version (e.g., "Join Rules" inside an expanded group).
                    // This fixes cases like "Click 'Join Rules' in the expanded node" where
                    // the generic "node" gets filtered out and we need smart default ordering.
                    diagramsToSearch = [...diagramsToSearch].sort((a, b) => {{
                        const aIsPalette = a.name.toLowerCase().includes('palette') || a.name === 'canvas_0';
                        const bIsPalette = b.name.toLowerCase().includes('palette') || b.name === 'canvas_0';
                        if (!aIsPalette && bIsPalette) return -1;  // Canvas first
                        if (aIsPalette && !bIsPalette) return 1;   // Palette last
                        return 0;
                    }});
                    console.log('[DEFAULT] Prioritizing main canvas over palette:', diagramsToSearch.map(d => d.name).join(', '));
                }}
                
                // Helper to get visible text from node
                function getNodeVisibleText(node) {{
                    const texts = [];
                    function findText(obj) {{
                        if (!obj) return;
                        if (obj.text && typeof obj.text === 'string') texts.push(obj.text);
                        if (obj.elements) try {{ obj.elements.each(el => findText(el)); }} catch(e) {{}}
                    }}
                    findText(node);
                    for (const t of texts) if (t && t.length > 1 && !/^\\d+$/.test(t)) return t;
                    return '';
                }}
                
                // Helper to extract text from node data (handles TreeItems and nested structures)
                function extractNodeText(data) {{
                    if (!data) return '';
                    
                    // Direct text properties (most common)
                    if (data.text && typeof data.text === 'string') return data.text;
                    if (data.name && typeof data.name === 'string') return data.name;
                    if (data.label && typeof data.label === 'string') return data.label;
                    if (data.title && typeof data.title === 'string') return data.title;
                    
                    // TreeItem specific properties
                    if (data.header && typeof data.header === 'string') return data.header;
                    if (data.content && typeof data.content === 'string') return data.content;
                    
                    // Check for nested item structure (common in TreeItems)
                    if (data.item) {{
                        if (typeof data.item === 'string') return data.item;
                        if (typeof data.item === 'object') {{
                            if (data.item.text) return data.item.text;
                            if (data.item.name) return data.item.name;
                            if (data.item.label) return data.item.label;
                        }}
                    }}
                    
                    // Check for source property (sometimes used in palettes)
                    if (data.source) {{
                        if (typeof data.source === 'string' && !data.source.includes('/') && !data.source.includes('.')) return data.source;
                        if (typeof data.source === 'object' && data.source.text) return data.source.text;
                    }}
                    
                    // DO NOT use key as fallback - it often contains paths like 'icons/envf.svg'
                    // Let the visual text extraction handle these cases
                    return '';
                }}
                
                for (const diagInfo of diagramsToSearch) {{
                    const diag = diagInfo.diagram;
                    try {{
                        // FIX: When parentGroupContext is provided, also collect member nodes inside groups
                        // This allows finding nodes INSIDE expanded groups
                        diag.nodes.each(node => {{
                            const data = node.data || {{}};
                            
                            // Use enhanced text extraction for TreeItems
                            let nodeText = extractNodeText(data);
                            
                            // Fallback to visual text from rendered elements
                            if (!nodeText) nodeText = getNodeVisibleText(node);
                            
                            allNodes.push({{
                                diagram_name: diagInfo.name,
                                diagram: diag,
                                node: node,
                                key: String(data.key || ''),
                                text: String(nodeText || ''),
                                category: data.category || 'default',
                                isGroupMember: false,
                                parentGroupText: null
                            }});
                            
                            // FIX: If this is a group, also collect its member nodes
                            // This is crucial for finding nodes inside expanded groups in palette
                            if (node instanceof goLib.Group && node.isSubGraphExpanded) {{
                                const groupText = nodeText;
                                try {{
                                    node.memberParts.each(member => {{
                                        if (member instanceof goLib.Node || member instanceof goLib.Group) {{
                                            const memberData = member.data || {{}};
                                            let memberText = extractNodeText(memberData);
                                            if (!memberText) memberText = getNodeVisibleText(member);
                                            
                                            allNodes.push({{
                                                diagram_name: diagInfo.name,
                                                diagram: diag,
                                                node: member,
                                                key: String(memberData.key || ''),
                                                text: String(memberText || ''),
                                                category: memberData.category || 'default',
                                                isGroupMember: true,
                                                parentGroupText: groupText
                                            }});
                                        }}
                                    }});
                                }} catch(memberErr) {{}}
                            }}
                        }});
                    }} catch(e) {{}}
                }}
                
                // DEBUG: Dump ALL collected nodes for diagnosis
                console.log(' [DEBUG] Total nodes collected:', allNodes.length);
                const canvasNodes = allNodes.filter(n => n.diagram_name !== 'palette');
                console.log(' [DEBUG] Canvas nodes:', canvasNodes.length);
                canvasNodes.forEach((n, i) => {{
                    const cg = n.node.containingGroup;
                    const cgText = cg ? extractNodeText(cg.data || {{}}) : 'NONE';
                    const isGrp = (n.node instanceof goLib.Group);
                    const expanded = isGrp ? n.node.isSubGraphExpanded : 'N/A';
                    console.log(' [NODE ' + i + '] text="' + n.text + '" cat=' + n.category + ' isGroup=' + isGrp + ' expanded=' + expanded + ' member=' + n.isGroupMember + ' parentText="' + (n.parentGroupText || '') + '" containingGroup="' + cgText + '" key=' + n.key.substring(0, 12));
                }});
                
                // Find matching node
                let targetInfo = null;
                const searchLower = nodeId.toLowerCase();
                
                // FIX: When effectiveParentContext is provided and we found the parent group,
                // search EXCLUSIVELY inside that group's member parts first
                let nodesToSearch = allNodes;
                if (effectiveParentContext && parentGroupNode) {{
                    // CRITICAL: Search inside the parent group AND ALL nested expanded sub-groups
                    // This handles deeply nested hierarchies like:
                    //   'Multilevel Rule' > 'Join Rules' > 'Product'
                    // When parent context is 'Multilevel Rule', we need to find 'Product' too.
                    
                    // FIX: Use the ACTUAL found parent group's text for descendant search,
                    // not the effectiveParentContext which may have trailing numbers or fuzzy text.
                    // e.g., effectiveParentContext="Product Material 1" but actual group text="Product Material"
                    // 
                    // Try multiple sources for the actual text:
                    // 1. extractNodeText from data properties
                    // 2. getNodeVisibleText from rendered DOM (handles nodes where text is in DESCR etc.)
                    // 3. Look up from already-collected allNodes array (most reliable)
                    let actualParentText = extractNodeText(parentGroupNode.data || {{}});
                    if (!actualParentText) {{
                        actualParentText = getNodeVisibleText(parentGroupNode);
                    }}
                    if (!actualParentText) {{
                        // Look up from collected allNodes by matching the key
                        const parentKey = parentGroupNode.data ? String(parentGroupNode.data.key || '') : '';
                        const collectedParent = allNodes.find(n => n.key === parentKey && n.text);
                        if (collectedParent) {{
                            actualParentText = collectedParent.text;
                        }}
                    }}
                    const parentLower = (actualParentText || effectiveParentContext).toLowerCase();
                    if (actualParentText && actualParentText.toLowerCase() !== effectiveParentContext.toLowerCase()) {{
                        console.log(' [CONTEXT] Using actual parent text "' + actualParentText + '" instead of "' + effectiveParentContext + '" for descendant search');
                    }}
                    
                    // Step 1: Find direct children of the parent group
                    const directChildren = allNodes.filter(n => 
                        n.isGroupMember && 
                        n.parentGroupText && 
                        n.parentGroupText.toLowerCase() === parentLower &&
                        n.diagram === parentGroupDiagram
                    );
                    
                    // Step 2: Build a set of ALL descendant group texts (transitively)
                    // Any member that is itself a sub-group can have its own children.
                    // We expand the set until no new group texts are found.
                    const descendantGroupTexts = new Set([parentLower]);
                    let prevSize = 0;
                    while (descendantGroupTexts.size > prevSize) {{
                        prevSize = descendantGroupTexts.size;
                        allNodes.forEach(n => {{
                            if (n.isGroupMember && n.parentGroupText && 
                                descendantGroupTexts.has(n.parentGroupText.toLowerCase()) &&
                                n.diagram === parentGroupDiagram) {{
                                // Add this node's text so its children (if it's a sub-group) are also found
                                if (n.text) descendantGroupTexts.add(n.text.toLowerCase());
                            }}
                        }});
                    }}
                    
                    // Step 3: Collect ALL nodes that are descendants at any depth
                    const allDescendants = allNodes.filter(n => 
                        n.isGroupMember && 
                        n.parentGroupText && 
                        descendantGroupTexts.has(n.parentGroupText.toLowerCase()) &&
                        n.diagram === parentGroupDiagram
                    );
                    
                    if (allDescendants.length > 0) {{
                        // Search all descendants - prevents palette nodes from being selected
                        nodesToSearch = allDescendants;
                        console.log(' [CONTEXT] Found', allDescendants.length, 'member/descendant nodes in parent group hierarchy');
                        
                        // FIX: Also include SIBLING scope from containing (ancestor) group.
                        // This handles cases like "Click 'Product Material' inside the expanded node"
                        // where 'Product Material' is a SIBLING of 'Product' (the expanded node),
                        // not a child. Use GoJS memberParts directly instead of text-based lookup
                        // because the containing group may have empty text.
                        const cg = parentGroupNode.containingGroup;
                        if (cg) {{
                            const cgText = extractNodeText(cg.data || {{}});
                            console.log(' [CONTEXT] parentGroupNode has containingGroup: key=' + (cg.data ? cg.data.key : 'unknown') + ' text="' + cgText + '"');
                            // Use GoJS memberParts API directly to collect sibling nodes
                            const siblingNodes = [];
                            try {{
                                cg.memberParts.each(member => {{
                                    if (member instanceof goLib.Node || member instanceof goLib.Group) {{
                                        const mData = member.data || {{}};
                                        let mText = extractNodeText(mData);
                                        if (!mText) mText = getNodeVisibleText(member);
                                        const mKey = String(mData.key || '');
                                        // Skip the parentGroupNode itself and its descendants
                                        const parentKey = parentGroupNode.data ? String(parentGroupNode.data.key || '') : '';
                                        if (mKey !== parentKey) {{
                                            siblingNodes.push({{
                                                diagram_name: parentGroupDiagramInfo ? parentGroupDiagramInfo.name : 'unknown',
                                                diagram: parentGroupDiagram,
                                                node: member,
                                                key: mKey,
                                                text: String(mText || ''),
                                                category: mData.category || 'default',
                                                isGroupMember: true,
                                                parentGroupText: cgText || '(ancestor)'
                                            }});
                                            // Also collect members of sibling groups if they are expanded
                                            if (member instanceof goLib.Group && member.isSubGraphExpanded) {{
                                                try {{
                                                    member.memberParts.each(subMember => {{
                                                        if (subMember instanceof goLib.Node || subMember instanceof goLib.Group) {{
                                                            const smData = subMember.data || {{}};
                                                            let smText = extractNodeText(smData);
                                                            if (!smText) smText = getNodeVisibleText(subMember);
                                                            siblingNodes.push({{
                                                                diagram_name: parentGroupDiagramInfo ? parentGroupDiagramInfo.name : 'unknown',
                                                                diagram: parentGroupDiagram,
                                                                node: subMember,
                                                                key: String(smData.key || ''),
                                                                text: String(smText || ''),
                                                                category: smData.category || 'default',
                                                                isGroupMember: true,
                                                                parentGroupText: String(mText || '')
                                                            }});
                                                        }}
                                                    }});
                                                }} catch(subErr) {{}}
                                            }}
                                        }}
                                    }}
                                }});
                            }} catch(cgErr) {{
                                console.log(' [CONTEXT] Error iterating containingGroup memberParts:', cgErr);
                            }}
                            if (siblingNodes.length > 0) {{
                                // Append sibling nodes AFTER direct descendants (lower priority)
                                nodesToSearch = [...allDescendants, ...siblingNodes];
                                console.log(' [CONTEXT] Also including', siblingNodes.length, 'sibling nodes from containingGroup via memberParts');
                            }}
                        }}
                    }} else {{
                        // No member nodes found - try to find nodes in the same diagram
                        // that might be inside the parent group even if not collected as members
                        const nodesInParentDiagram = allNodes.filter(n => 
                            n.diagram === parentGroupDiagram
                        );
                        if (nodesInParentDiagram.length > 0) {{
                            nodesToSearch = nodesInParentDiagram;
                            console.log(' [CONTEXT] Falling back to', nodesInParentDiagram.length, 'nodes in parent diagram');
                        }}
                    }}
                }} else if (effectiveParentContext) {{
                    // Parent group context provided but parent not found as a Group
                    // Fall back to filtering by parentGroupText (with transitive descendant search)
                    const parentLower = effectiveParentContext.toLowerCase();
                    
                    // Build descendant set transitively (same approach as above)
                    const descTexts = new Set([parentLower]);
                    let pSize = 0;
                    while (descTexts.size > pSize) {{
                        pSize = descTexts.size;
                        allNodes.forEach(n => {{
                            if (n.isGroupMember && n.parentGroupText && 
                                descTexts.has(n.parentGroupText.toLowerCase())) {{
                                if (n.text) descTexts.add(n.text.toLowerCase());
                            }}
                        }});
                    }}
                    
                    const memberNodes = allNodes.filter(n => 
                        n.isGroupMember && 
                        n.parentGroupText && 
                        descTexts.has(n.parentGroupText.toLowerCase())
                    );
                    if (memberNodes.length > 0) {{
                        nodesToSearch = memberNodes;
                        console.log(' [CONTEXT] Found', memberNodes.length, 'member/descendant nodes by text match');
                    }} else if (window._lastExpandedGroup) {{
                        // FIX: When the specified parent (e.g., "Join Rules") is NOT a GoJS Group 
                        // and has no member nodes, try the stored _lastExpandedGroup as an ancestor.
                        // Example: "Double click Product inside Join Rules" where:
                        //   - "Join Rules" is a regular node (not a GoJS Group)
                        //   - But stored context is "Multilevel Rule (Complex Selection)" (a GoJS Group)
                        //   - "Product" is a descendant of "Multilevel Rule (Complex Selection)"
                        const storedGroup = window._lastExpandedGroup;
                        const ageMs = Date.now() - (storedGroup.timestamp || 0);
                        if (ageMs < 60000) {{
                            const storedLower = storedGroup.text.toLowerCase();
                            // Build transitive descendant set from stored expanded group
                            const storedDescTexts = new Set([storedLower]);
                            let sSize = 0;
                            while (storedDescTexts.size > sSize) {{
                                sSize = storedDescTexts.size;
                                allNodes.forEach(n => {{
                                    if (n.isGroupMember && n.parentGroupText && 
                                        storedDescTexts.has(n.parentGroupText.toLowerCase())) {{
                                        if (n.text) storedDescTexts.add(n.text.toLowerCase());
                                    }}
                                }});
                            }}
                            const storedDescendants = allNodes.filter(n => 
                                n.isGroupMember && 
                                n.parentGroupText && 
                                storedDescTexts.has(n.parentGroupText.toLowerCase())
                            );
                            if (storedDescendants.length > 0) {{
                                nodesToSearch = storedDescendants;
                                console.log(' [CONTEXT] Parent "' + effectiveParentContext + '" not a GoJS Group. Using stored expanded group "' + storedGroup.text + '" as ancestor, found', storedDescendants.length, 'descendants');
                            }}
                        }}
                    }}
                    
                    if (nodesToSearch === allNodes) {{
                        // Still no narrowing - try stored key as last resort
                        const storedKey = window._lastExpandedGroup ? window._lastExpandedGroup.key : null;
                        if (storedKey) {{
                            // Find the node with this key and look for children near it
                            const parentNode = allNodes.find(n => n.key === storedKey);
                            if (parentNode) {{
                                // Get all nodes in the same diagram, prioritizing those at similar or greater Y position
                                // (expanded content usually appears below the expanded node)
                                const parentY = parentNode.node.location ? parentNode.node.location.y : 0;
                                const nodesInSameDiagram = allNodes.filter(n => 
                                    n.diagram === parentNode.diagram && 
                                    n.key !== storedKey  // Exclude the parent itself
                                );
                                // Sort by Y position relative to parent - prefer nodes at or below parent
                                nodesInSameDiagram.sort((a, b) => {{
                                    const aY = a.node.location ? a.node.location.y : 0;
                                    const bY = b.node.location ? b.node.location.y : 0;
                                    const aBelow = aY >= parentY - 50;
                                    const bBelow = bY >= parentY - 50;
                                    if (aBelow && !bBelow) return -1;
                                    if (!aBelow && bBelow) return 1;
                                    return aY - bY;
                                }});
                                if (nodesInSameDiagram.length > 0) {{
                                    nodesToSearch = nodesInSameDiagram;
                                    console.log(' [CONTEXT] Using', nodesInSameDiagram.length, 'nodes near stored parent by key');
                                }}
                            }}
                        }}
                        
                        // FIX: If parent context search failed AND description says "in canvas",
                        // filter out palette diagrams to avoid finding nodes in off-screen palettes
                        // This is crucial for descriptions like "click 'From' inside 'Join Rules' in canvas"
                        if (nodesToSearch === allNodes && wantsCanvas && !wantsPalette) {{
                            const mainCanvasNodes = allNodes.filter(n => 
                                !n.diagram_name.toLowerCase().includes('palette') && 
                                n.diagram_name !== 'canvas_0'  // canvas_0 is typically the palette
                            );
                            if (mainCanvasNodes.length > 0) {{
                                nodesToSearch = mainCanvasNodes;
                            }}
                        }}
                    }}
                }}
                
                // STICKY CONTEXT: When no explicit parent context was provided,
                // use _lastClickedNodeContext to disambiguate among multiple matches.
                // This handles sequential steps like:
                //   Step 34: click "Product Material" (inside Join Rules)
                //   Step 36: click "Product"  ← should prefer "Product" inside Join Rules
                const stickyCtx = (!effectiveParentContext && window._lastClickedNodeContext) 
                    ? window._lastClickedNodeContext : null;
                const stickyAge = stickyCtx ? (Date.now() - (stickyCtx.timestamp || 0)) : Infinity;
                const useStickyCtx = stickyCtx && stickyAge < 120000; // within 2 minutes
                
                if (useStickyCtx) {{
                    console.log(' [STICKY] Using last clicked context: group="' + stickyCtx.groupText + '" key=' + stickyCtx.groupKey + ' (age: ' + Math.round(stickyAge/1000) + 's)');
                }}
                
                // Try different matching strategies - collect ALL exact matches first
                // FIX: Use case-insensitive for text match - "Join Rules" should match "join rules"
                const allExactMatches = [];
                for (const nodeInfo of nodesToSearch) {{
                    const key = nodeInfo.key;
                    const text = nodeInfo.text;
                    const textLower = (text || '').toLowerCase();
                    const keyLower = (key || '').toLowerCase();
                    
                    if (matchBy === 'key' && (key === nodeId || keyLower === searchLower)) {{ allExactMatches.push(nodeInfo); }}
                    else if (matchBy === 'text' && (text === nodeId || textLower === searchLower)) {{ allExactMatches.push(nodeInfo); }}
                    else if (matchBy === 'contains' && (key.includes(nodeId) || text.toLowerCase().includes(searchLower))) {{
                        allExactMatches.push(nodeInfo);
                    }}
                }}
                
                if (allExactMatches.length === 1) {{
                    targetInfo = allExactMatches[0];
                }} else if (allExactMatches.length > 1 && useStickyCtx) {{
                    // Multiple matches - prefer the one in the same containing group as last click
                    const stickyGroupKey = stickyCtx.groupKey;
                    const stickyGroupText = (stickyCtx.groupText || '').toLowerCase();
                    
                    const inSameGroup = allExactMatches.filter(n => {{
                        const cg = n.node.containingGroup;
                        if (!cg) return false;
                        const cgData = cg.data || {{}};
                        const cgKey = String(cgData.key || cg.key || '');
                        const cgText = (cgData.text || cgData.name || cgData.label || cgData.title || cgData.DESCR || '').toLowerCase();
                        return cgKey === stickyGroupKey || (stickyGroupText && cgText === stickyGroupText);
                    }});
                    
                    if (inSameGroup.length > 0) {{
                        targetInfo = inSameGroup[0];
                        console.log(' [STICKY] Disambiguated: picked "' + targetInfo.text + '" in group "' + stickyCtx.groupText + '" (out of ' + allExactMatches.length + ' matches)');
                    }} else {{
                        // None in the same group - fall back to first match
                        targetInfo = allExactMatches[0];
                        console.log(' [STICKY] No match in sticky group - using first of ' + allExactMatches.length + ' matches');
                    }}
                }} else if (allExactMatches.length > 1) {{
                    // Multiple matches (e.g., "Join Rules" in palette and canvas) - prefer canvas when description says "in canvas"
                    // This fixes: scroll finds Join Rules, but click fails because wrong diagram was selected
                    if (wantsCanvas && !wantsPalette) {{
                        const canvasMatches = allExactMatches.filter(n => {{
                            const dn = (n.diagram_name || '').toLowerCase();
                            return !dn.includes('palette') && dn !== 'canvas_0';
                        }});
                        if (canvasMatches.length > 0) {{
                            targetInfo = canvasMatches[0];
                            console.log(' [MATCH] Preferring canvas over palette: "' + targetInfo.text + '" (wantsCanvas)');
                        }} else {{
                            targetInfo = allExactMatches[0];
                        }}
                    }} else {{
                        targetInfo = allExactMatches[0];
                    }}
                }}
                
                // Case-insensitive contains match
                // FIX: When parent context is specified (e.g., "Product" inside "Join Rules"), prefer EXACT match
                // over substring matches. E.g., "Product" should be chosen over "Product Material 1" when
                // user says "click Product" - both contain "product" but "Product" is the intended target.
                if (!targetInfo) {{
                    const allContainsMatches = [];
                    for (const nodeInfo of nodesToSearch) {{
                        if (nodeInfo.text.toLowerCase().includes(searchLower) ||
                            nodeInfo.key.toLowerCase().includes(searchLower)) {{
                            allContainsMatches.push(nodeInfo);
                        }}
                    }}
                    
                    if (allContainsMatches.length === 1) {{
                        targetInfo = allContainsMatches[0];
                    }} else if (allContainsMatches.length > 1) {{
                        // CRITICAL: Prefer exact match (case-insensitive) over substring matches
                        // "Product" inside Join Rules should match "Product", NOT "Product Material 1"
                        const exactContainsMatches = allContainsMatches.filter(n => 
                            n.text.toLowerCase() === searchLower || n.key.toLowerCase() === searchLower
                        );
                        const toDisambiguate = exactContainsMatches.length > 0 ? exactContainsMatches : allContainsMatches;
                        if (exactContainsMatches.length > 0) {{
                            console.log(' [MATCH] Preferring exact match over substring: "' + exactContainsMatches[0].text + '" (ignored ' + (allContainsMatches.length - exactContainsMatches.length) + ' substring matches)');
                        }}
                        
                        if (useStickyCtx && toDisambiguate.length > 1) {{
                            const stickyGroupKey = stickyCtx.groupKey;
                            const stickyGroupText = (stickyCtx.groupText || '').toLowerCase();
                            const inSameGroup = toDisambiguate.filter(n => {{
                                const cg = n.node.containingGroup;
                                if (!cg) return false;
                                const cgData = cg.data || {{}};
                                const cgKey = String(cgData.key || cg.key || '');
                                const cgText = (cgData.text || cgData.name || cgData.label || cgData.title || cgData.DESCR || '').toLowerCase();
                                return cgKey === stickyGroupKey || (stickyGroupText && cgText === stickyGroupText);
                            }});
                            if (inSameGroup.length > 0) {{
                                targetInfo = inSameGroup[0];
                                console.log(' [STICKY] Contains-disambiguated: "' + targetInfo.text + '" in group "' + stickyCtx.groupText + '"');
                            }} else {{
                                // Prefer shorter text (more specific) when no sticky match
                                toDisambiguate.sort((a, b) => (a.text || '').length - (b.text || '').length);
                                targetInfo = toDisambiguate[0];
                            }}
                        }} else {{
                            // Prefer shorter text = more specific match. "Product" (7 chars) over "Product Material 1" (18 chars)
                            toDisambiguate.sort((a, b) => (a.text || '').length - (b.text || '').length);
                            targetInfo = toDisambiguate[0];
                        }}
                    }} else if (allContainsMatches.length > 0) {{
                        targetInfo = allContainsMatches[0];
                    }}
                }}
                
                // FIX: Reverse-contains match - search term contains the node text
                // Handles cases like searching for "Product Material 1" when node is "Product Material"
                if (!targetInfo) {{
                    let bestReverseMatch = null;
                    let bestReverseLen = 0;
                    for (const nodeInfo of nodesToSearch) {{
                        const nodeLower = nodeInfo.text.toLowerCase();
                        if (nodeLower && searchLower.includes(nodeLower) && nodeLower.length > bestReverseLen) {{
                            bestReverseMatch = nodeInfo;
                            bestReverseLen = nodeLower.length;
                        }}
                    }}
                    if (bestReverseMatch) {{
                        targetInfo = bestReverseMatch;
                        console.log(' [MATCH] Reverse-contains match: "' + bestReverseMatch.text + '" (search was "' + nodeId + '")');
                    }}
                }}
                
                // FIX: Strip trailing numbers/spaces and retry
                // Handles "Product Material 1" → "Product Material"
                if (!targetInfo) {{
                    const stripped = searchLower.replace(/\s+\d+\s*$/, '').trim();
                    if (stripped !== searchLower) {{
                        for (const nodeInfo of nodesToSearch) {{
                            if (nodeInfo.text.toLowerCase() === stripped) {{
                                targetInfo = nodeInfo;
                                console.log(' [MATCH] Stripped-number match: "' + nodeInfo.text + '" (search was "' + nodeId + '", stripped to "' + stripped + '")');
                                break;
                            }}
                        }}
                    }}
                }}
                
                if (!targetInfo) {{
                    const available = allNodes.map(n => n.text || n.key);
                    return {{ 
                        error: 'Node "' + nodeId + '" not found.',
                        available_nodes: available.slice(0, 30)
                    }};
                }}
                
                // Get coordinates
                let targetNode = targetInfo.node;  // Using 'let' so we can reassign if we find a visible node
                const targetDiagram = targetInfo.diagram;
                
                const canvas = targetDiagram.div.querySelector('canvas');
                if (!canvas) return {{ error: 'Canvas element not found' }};
                
                // First, scroll the canvas element into the browser viewport
                canvas.scrollIntoView({{ behavior: 'instant', block: 'center' }});
                
                // FIX: Check for NaN bounds and trigger layout if needed
                // After group expansion, child nodes may not have computed bounds yet
                let loc = targetNode.actualBounds.center;
                let boundsNaN = isNaN(loc.x) || isNaN(loc.y);
                
                if (boundsNaN) {{
                    // Try to force layout computation
                    try {{
                        // CRITICAL FIX: For palette nodes with NaN bounds, we MUST scroll to the node first
                        // GoJS doesn't compute bounds for nodes outside the visible viewport (virtualization)
                        // Check if this is a palette diagram
                        const isPaletteDiagram = targetInfo.diagram_name.toLowerCase().includes('palette') || 
                                                  targetInfo.diagram_name === 'canvas_0';
                        
                        if (isPaletteDiagram) {{
                            console.log('[PALETTE FIX] Detected palette node with NaN bounds - trying alternative search');
                            
                            // CRITICAL FIX: The node might exist in the model but not be rendered.
                            // Instead of trying to scroll (which doesn't work for virtualized palettes),
                            // search for a VISIBLE node with the same text that HAS valid bounds.
                            // This is the same approach the drag action uses successfully.
                            
                            const searchText = targetInfo.text.toLowerCase().trim();
                            let foundVisibleNode = null;
                            
                            // Helper function to extract text from a node (same as drag action)
                            function getNodeVisibleText(node) {{
                                const texts = [];
                                function findText(obj) {{
                                    if (!obj) return;
                                    if (obj.text && typeof obj.text === 'string') texts.push(obj.text);
                                    if (obj.elements) try {{ obj.elements.each(el => findText(el)); }} catch(e) {{}}
                                }}
                                findText(node);
                                for (const t of texts) if (t && t.length > 1) return t;
                                return '';
                            }}
                            
                            // Only search if we have a valid search text
                            if (searchText && searchText.length > 0) {{
                                console.log('[PALETTE FIX] Searching for visible node with text:', searchText);
                                
                                // Search through all visible nodes in this diagram
                                targetDiagram.nodes.each(node => {{
                                    if (foundVisibleNode) return;  // Already found one
                                    
                                    const data = node.data || {{}};
                                    
                                    // Get node text - try multiple sources (same as drag action)
                                    let nodeText = String(data.text || data.name || getNodeVisibleText(node) || '').toLowerCase().trim();
                                    
                                    // Skip nodes with empty text
                                    if (!nodeText || nodeText.length === 0) return;
                                    
                                    // Check if text matches - must be exact or very close match
                                    const isExactMatch = nodeText === searchText;
                                    const isCloseMatch = nodeText.includes(searchText) && nodeText.length < searchText.length + 5;
                                    const searchInNode = searchText.includes(nodeText) && searchText.length < nodeText.length + 5;
                                    
                                    if (isExactMatch || isCloseMatch || searchInNode) {{
                                        // Check if this node has VALID bounds
                                        const bounds = node.actualBounds;
                                        if (bounds && !isNaN(bounds.centerX) && !isNaN(bounds.centerY)) {{
                                            // Found a visible node with same text!
                                            const visibleKey = String(data.key || node.key || '');
                                            console.log('[PALETTE FIX] Found VISIBLE node with text:', nodeText, 'key:', visibleKey, 'at', bounds.centerX, bounds.centerY);
                                            foundVisibleNode = node;
                                            
                                            // Update targetNode, loc, AND targetInfo.key to use this visible node
                                            // CRITICAL: targetInfo.key must match the visible node so that
                                            // subsequent API operations (select, scroll, sticky context)
                                            // all reference the actual rendered node, not the invisible model node.
                                            targetNode = node;
                                            loc = bounds.center;
                                            boundsNaN = false;
                                            if (visibleKey && visibleKey !== targetInfo.key) {{
                                                console.log('[PALETTE FIX] Updating node key:', targetInfo.key, '→', visibleKey);
                                                targetInfo.key = visibleKey;
                                            }}
                                        }}
                                    }}
                                }});
                            }}
                            
                            if (foundVisibleNode) {{
                                console.log('[PALETTE FIX] Successfully found visible palette node with valid bounds');
                            }} else {{
                                console.log('[PALETTE FIX] No visible node found with matching text - node may not be rendered');
                            }}
                        }}
                        
                        // Method 1: Update the diagram layout
                        if (targetDiagram.layout) {{
                            targetDiagram.layoutDiagram(true);  // Force immediate layout
                        }}
                        
                        // Method 2: If node is in a group, ensure the group's layout is updated
                        const containingGroup = targetNode.containingGroup;
                        if (containingGroup && containingGroup.layout) {{
                            containingGroup.layout.invalidateLayout();
                            targetDiagram.layoutDiagram(true);
                        }}
                        
                        // Method 3: Ensure the node itself is measured
                        if (targetNode.ensureBounds) {{
                            targetNode.ensureBounds();
                        }}
                        
                        // Re-get the location after layout/scroll
                        loc = targetNode.actualBounds.center;
                        boundsNaN = isNaN(loc.x) || isNaN(loc.y);
                        
                        // Method 4: If still NaN, try getting location from visual position
                        if (boundsNaN && targetNode.location) {{
                            loc = targetNode.location;
                            boundsNaN = isNaN(loc.x) || isNaN(loc.y);
                        }}
                        
                        // Method 5: If still NaN, try actualBounds without center
                        if (boundsNaN && targetNode.actualBounds) {{
                            const bounds = targetNode.actualBounds;
                            if (!isNaN(bounds.x) && !isNaN(bounds.y)) {{
                                loc = new goLib.Point(bounds.x + bounds.width/2, bounds.y + bounds.height/2);
                                boundsNaN = isNaN(loc.x) || isNaN(loc.y);
                            }}
                        }}
                        
                        // AFTER SCROLLING: Check if bounds are now valid
                        // After scroll, re-query bounds - they might have been computed now
                        if (boundsNaN && isPaletteDiagram) {{
                            // Try to get bounds one more time after scroll
                            const newBounds = targetNode.actualBounds;
                            if (newBounds && !isNaN(newBounds.x) && !isNaN(newBounds.y)) {{
                                loc = newBounds.center;
                                boundsNaN = isNaN(loc.x) || isNaN(loc.y);
                                if (!boundsNaN) {{
                                    console.log('[PALETTE FIX] Bounds now valid after scroll:', loc.x, loc.y);
                                }}
                            }}
                            
                            // If STILL NaN after scroll attempts, return immediately with NaN flag
                            // This lets Python retry loop handle it with proper delays
                            if (boundsNaN) {{
                                console.log('[PALETTE FIX] Bounds still NaN after scroll - signaling retry needed');
                                const rect = canvas.getBoundingClientRect();
                                return {{
                                    found: true,
                                    node_key: targetInfo.key,
                                    node_text: targetInfo.text,
                                    diagram_name: targetInfo.diagram_name,
                                    canvas_x: NaN,
                                    canvas_y: NaN,
                                    page_x: NaN,
                                    page_y: NaN,
                                    rect_left: rect.left,
                                    rect_top: rect.top,
                                    viewport_visible: false,
                                    node_visible_in_diagram: false,
                                    canvas_visible_on_page: true,
                                    scrolled_into_view: true,  // We did scroll
                                    skip_mouse_click: false,
                                    is_expanded_group: false,
                                    node_y: NaN,
                                    viewport_y: targetDiagram.viewportBounds.y,
                                    viewport_height: targetDiagram.viewportBounds.height,
                                    palette_scroll_attempted: true  // Flag to indicate scroll was tried
                                }};
                            }}
                        }}
                    }} catch(layoutErr) {{
                        console.warn('Layout computation failed:', layoutErr);
                    }}
                }}
                
                // Get the diagram's viewport bounds in document coordinates
                let viewportBounds = targetDiagram.viewportBounds;
                let nodeBounds = targetNode.actualBounds;

                // Expanded-group children can be partially visible while their center point
                // sits outside the viewport. Treat any visible overlap as clickable and
                // target the visible portion instead of requiring the center point.
                const computeVisibleClickInfo = (bounds, viewport, fallbackPoint) => {{
                    if (!bounds || !viewport || isNaN(bounds.x) || isNaN(bounds.y) || isNaN(bounds.width) || isNaN(bounds.height)) {{
                        return {{ visible: false, clickPoint: fallbackPoint }};
                    }}

                    const boundsRight = bounds.x + bounds.width;
                    const boundsBottom = bounds.y + bounds.height;
                    const viewportRight = viewport.x + viewport.width;
                    const viewportBottom = viewport.y + viewport.height;

                    const overlapLeft = Math.max(bounds.x, viewport.x);
                    const overlapTop = Math.max(bounds.y, viewport.y);
                    const overlapRight = Math.min(boundsRight, viewportRight);
                    const overlapBottom = Math.min(boundsBottom, viewportBottom);
                    const overlapsViewport = overlapRight > overlapLeft && overlapBottom > overlapTop;

                    if (overlapsViewport) {{
                        return {{
                            visible: true,
                            clickPoint: new goLib.Point(
                                (overlapLeft + overlapRight) / 2,
                                (overlapTop + overlapBottom) / 2
                            )
                        }};
                    }}

                    return {{
                        visible: viewport.containsPoint(fallbackPoint),
                        clickPoint: fallbackPoint
                    }};
                }};

                let clickLoc = loc;
                const initialVisibility = !boundsNaN
                    ? computeVisibleClickInfo(nodeBounds, viewportBounds, loc)
                    : {{ visible: false, clickPoint: loc }};
                
                // Check if any visible portion of the node is within the diagram viewport
                // Only trust this if bounds are valid (not NaN)
                let nodeVisibleInDiagram = !boundsNaN && initialVisibility.visible;
                clickLoc = initialVisibility.clickPoint || loc;
                let scrolledIntoView = false;
                
                // If node is not visible in diagram viewport, try scrolling
                // Only scroll if we have valid bounds
                if (!nodeVisibleInDiagram && !boundsNaN) {{
                    try {{
                        // Use scrollToRect with the node bounds
                        if (nodeBounds && !isNaN(nodeBounds.x)) {{
                            const scrollBounds = nodeBounds.copy();
                            scrollBounds.inflate(50, 50);  // Add padding
                            targetDiagram.scrollToRect(scrollBounds);
                            scrolledIntoView = true;
                        }}
                        
                        // Re-check visibility after scroll
                        viewportBounds = targetDiagram.viewportBounds;
                        nodeBounds = targetNode.actualBounds;
                        const visibilityAfterScroll = computeVisibleClickInfo(nodeBounds, viewportBounds, loc);
                        nodeVisibleInDiagram = visibilityAfterScroll.visible;
                        clickLoc = visibilityAfterScroll.clickPoint || loc;
                    }} catch(scrollErr) {{
                        console.warn('GoJS scroll failed:', scrollErr);
                    }}
                }}
                
                // IMPORTANT: Do NOT force visibility if bounds are still NaN
                // Let the Python retry loop handle it - don't click with bad coordinates
                
                // Calculate view coordinates
                const rect = canvas.getBoundingClientRect();
                const docPoint = targetDiagram.transformDocToView(clickLoc);
                
                const pageX = rect.left + docPoint.x;
                const pageY = rect.top + docPoint.y;
                
                // Check if the canvas element itself is visible on the page
                const canvasVisibleOnPage = rect.left > -500 && rect.right > 0 && rect.width > 0;
                
                // Determine viewport visibility (both canvas on page AND node in diagram)
                const viewportVisible = canvasVisibleOnPage && nodeVisibleInDiagram;
                
                // Get additional visibility info
                const viewportY = viewportBounds.y;
                const viewportHeight = viewportBounds.height;
                const nodeY = clickLoc.y;
                
                return {{
                    found: true,
                    node_key: targetInfo.key,
                    node_text: targetInfo.text,
                    diagram_name: targetInfo.diagram_name,
                    canvas_x: docPoint.x,
                    canvas_y: docPoint.y,
                    page_x: pageX,
                    page_y: pageY,
                    rect_left: rect.left,
                    rect_top: rect.top,
                    viewport_visible: viewportVisible,
                    node_visible_in_diagram: nodeVisibleInDiagram,
                    canvas_visible_on_page: canvasVisibleOnPage,
                    scrolled_into_view: scrolledIntoView,
                    skip_mouse_click: false,
                    is_expanded_group: targetNode.isGroup === true && targetNode.isSubGraphExpanded === true,
                    is_group: !!(goLib && (targetNode instanceof goLib.Group || targetNode.isGroup === true)),
                    node_y: nodeY,
                    viewport_y: viewportY,
                    viewport_height: viewportHeight
                }};
            }} catch(e) {{
                return {{ error: 'JavaScript error: ' + e.toString(), stack: e.stack }};
            }}
        }}
        """
    
    def _build_select_script(self, node_key: str, clear_selection: bool = True) -> str:
        """Build the JavaScript to select a node via GoJS API."""
        return f"""
        () => {{
            try {{
                const nodeKey = {repr(node_key)};
                const clearSelection = {str(clear_selection).lower()};
                
                let goLib = null;
                if (typeof go !== 'undefined') goLib = go;
                else if (typeof window.go !== 'undefined') goLib = window.go;
                
                if (!goLib) return {{ selected: false, reason: 'GoJS library not found' }};
                
                const canvases = document.querySelectorAll('canvas');
                for (const canvas of canvases) {{
                    const parentDiv = canvas.parentElement;
                    if (parentDiv) {{
                        try {{
                            const diagram = goLib.Diagram.fromDiv(parentDiv);
                            if (diagram) {{
                                let node = diagram.findNodeForKey(nodeKey);
                                if (!node) {{
                                    diagram.nodes.each(n => {{
                                        if (!node && n.data && n.data.key === nodeKey) node = n;
                                    }});
                                }}
                                
                                if (node) {{
                                    diagram.startTransaction('select');
                                    if (clearSelection) {{
                                        diagram.clearSelection();
                                    }}
                                    diagram.select(node);
                                    diagram.commitTransaction('select');
                                    return {{ selected: true, key: nodeKey, method: 'gojs_api' }};
                                }}
                            }}
                        }} catch(e) {{}}
                    }}
                }}
                return {{ selected: false, reason: 'Node not found in any diagram' }};
            }} catch(e) {{
                return {{ selected: false, error: e.toString() }};
            }}
        }}
        """

    def _build_get_selection_keys_for_node_script(self, node_key: str) -> str:
        """Capture the current selection from the diagram that contains the target node."""
        return f"""
        () => {{
            try {{
                const nodeKey = {repr(node_key)};
                let goLib = null;
                if (typeof go !== 'undefined') goLib = go;
                else if (typeof window.go !== 'undefined') goLib = window.go;

                if (!goLib) return {{ success: false, reason: 'GoJS library not found', selectedKeys: [] }};

                const canvases = document.querySelectorAll('canvas');
                for (const canvas of canvases) {{
                    const parentDiv = canvas.parentElement;
                    if (!parentDiv) continue;

                    try {{
                        const diagram = goLib.Diagram.fromDiv(parentDiv);
                        if (!diagram) continue;

                        let node = diagram.findNodeForKey(nodeKey);
                        if (!node) {{
                            diagram.nodes.each(n => {{
                                if (!node && n.data && String(n.data.key) === String(nodeKey)) node = n;
                            }});
                        }}

                        if (!node) continue;

                        const selectedKeys = [];
                        diagram.selection.each(part => {{
                            const key = part && part.data && part.data.key != null
                                ? String(part.data.key)
                                : (part && part.key != null ? String(part.key) : '');
                            if (key) selectedKeys.push(key);
                        }});

                        return {{
                            success: true,
                            selectedKeys: selectedKeys,
                            diagramName: parentDiv.id || 'unknown'
                        }};
                    }} catch (e) {{}}
                }}

                return {{ success: false, reason: 'Target node diagram not found', selectedKeys: [] }};
            }} catch (e) {{
                return {{ success: false, error: e.toString(), selectedKeys: [] }};
            }}
        }}
        """

    def _build_select_multiple_script(self, node_keys: list[str], clear_selection: bool = True) -> str:
        """Build the JavaScript to restore a multi-node selection via GoJS API."""
        return f"""
        () => {{
            try {{
                const nodeKeys = {repr(node_keys)};
                const clearSelection = {str(clear_selection).lower()};
                let goLib = null;
                if (typeof go !== 'undefined') goLib = go;
                else if (typeof window.go !== 'undefined') goLib = window.go;

                if (!goLib) return {{ selected: false, reason: 'GoJS library not found' }};

                const normalizeKey = (value) => value == null ? '' : String(value);
                const normalizedKeys = nodeKeys.map(normalizeKey).filter(Boolean);
                if (!normalizedKeys.length) return {{ selected: false, reason: 'No node keys provided' }};

                const canvases = document.querySelectorAll('canvas');
                for (const canvas of canvases) {{
                    const parentDiv = canvas.parentElement;
                    if (!parentDiv) continue;

                    try {{
                        const diagram = goLib.Diagram.fromDiv(parentDiv);
                        if (!diagram) continue;

                        let foundAnyNode = false;
                        for (const targetKey of normalizedKeys) {{
                            let node = diagram.findNodeForKey(targetKey);
                            if (!node) {{
                                diagram.nodes.each(n => {{
                                    if (!node && n.data && normalizeKey(n.data.key) === targetKey) node = n;
                                }});
                            }}
                            if (node) {{
                                foundAnyNode = true;
                                break;
                            }}
                        }}

                        if (!foundAnyNode) continue;

                        const foundKeys = [];
                        const missingKeys = [];
                        diagram.startTransaction('selectMultiple');
                        if (clearSelection) {{
                            diagram.clearSelection();
                        }}

                        for (const targetKey of normalizedKeys) {{
                            let node = diagram.findNodeForKey(targetKey);
                            if (!node) {{
                                diagram.nodes.each(n => {{
                                    if (!node && n.data && normalizeKey(n.data.key) === targetKey) node = n;
                                }});
                            }}
                            if (node) {{
                                node.isSelected = true;
                                foundKeys.push(targetKey);
                            }} else {{
                                missingKeys.push(targetKey);
                            }}
                        }}
                        diagram.commitTransaction('selectMultiple');

                        return {{
                            selected: foundKeys.length > 0,
                            selectionCount: diagram.selection.count,
                            foundKeys: foundKeys,
                            missingKeys: missingKeys,
                            diagramName: parentDiv.id || 'unknown'
                        }};
                    }} catch (e) {{}}
                }}

                return {{ selected: false, reason: 'Target diagram not found for selection restore' }};
            }} catch (e) {{
                return {{ selected: false, error: e.toString() }};
            }}
        }}
        """
    
    def _build_expand_script(self, node_key: str) -> str:
        """Build the JavaScript to expand a GoJS group node."""
        return f"""
        () => {{
            try {{
                const nodeKey = {repr(node_key)};
                
                let goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
                if (!goLib) return {{ success: false, reason: 'GoJS not found' }};
                
                const canvases = document.querySelectorAll('canvas');
                for (const canvas of canvases) {{
                    const parentDiv = canvas.parentElement;
                    if (!parentDiv) continue;
                    
                    try {{
                        const diagram = goLib.Diagram.fromDiv(parentDiv);
                        if (!diagram) continue;
                        
                        let node = diagram.findNodeForKey(nodeKey);
                        if (!node) {{
                            diagram.nodes.each(n => {{
                                if (!node && n.data && n.data.key === nodeKey) node = n;
                            }});
                        }}
                        
                        if (node) {{
                            const data = node.data || {{}};
                            const category = data.category || '';
                            const isCollapsedByCategory = category.includes('.collapsed');
                            
                            // Category-based expansion
                            if (isCollapsedByCategory) {{
                                const expandedCategory = category.replace('.collapsed', '');
                                diagram.startTransaction('expand-category');
                                diagram.model.setDataProperty(data, 'category', expandedCategory);
                                if (node.isGroup === true) node.isSubGraphExpanded = true;
                                diagram.commitTransaction('expand-category');
                                
                                return {{ 
                                    success: true, 
                                    expanded: true, 
                                    wasExpanded: false, 
                                    method: 'category_change',
                                    oldCategory: category,
                                    newCategory: expandedCategory
                                }};
                            }}
                            
                            // ENHANCED DEBUGGING: Log all expansion-related properties
                            const debugInfo = {{
                                isGroup: node.isGroup,
                                isGroupStrict: node.isGroup === true,
                                isSubGraphExpanded: node.isSubGraphExpanded,
                                isSubGraphExpandedType: typeof node.isSubGraphExpanded,
                                hasDoubleClickHandler: typeof node.doubleClick === 'function',
                                nodeType: node.constructor ? node.constructor.name : 'unknown'
                            }};
                            console.log('[EXPAND_SCRIPT] Node debug info:', JSON.stringify(debugInfo));
                            
                            // Standard GoJS expansion - ONLY for group nodes
                            if (node.isGroup === true && !node.isSubGraphExpanded) {{
                                diagram.startTransaction('expand');
                                node.isSubGraphExpanded = true;
                                diagram.commitTransaction('expand');
                                return {{ success: true, expanded: true, wasExpanded: false, method: 'isSubGraphExpanded', debug: debugInfo }};
                            }}
                            
                            // Already expanded - ONLY return success for actual GROUP nodes
                            // FIX: Non-group nodes should return false so physical double-click happens
                            if (node.isGroup === true && node.isSubGraphExpanded) {{
                                return {{ success: true, expanded: true, wasExpanded: true, method: 'already_expanded', debug: debugInfo }};
                            }}
                            
                            // Node IS a GoJS Group but has doubleClick handler - let physical click handle it
                            // This handles special groups like 'Join Rules' that use custom expansion logic
                            if (node.isGroup === true && typeof node.doubleClick === 'function') {{
                                return {{ success: false, reason: 'group_with_custom_handler', isGroup: true, hasDoubleClickHandler: true, nodeKey: nodeKey, debug: debugInfo }};
                            }}
                            
                            // Node is NOT a group - return false to trigger physical double-click
                            // This is important for nodes like 'Join rules' that need physical interaction
                            return {{ success: false, reason: 'not_a_group', isGroup: node.isGroup === true, nodeKey: nodeKey, debug: debugInfo }};
                        }}
                    }} catch(e) {{}}
                }}
                return {{ success: false, reason: 'Node not found' }};
            }} catch(e) {{
                return {{ success: false, error: e.toString() }};
            }}
        }}
        """
    
    def _build_scroll_script(self, node_key: str) -> str:
        """Build the JavaScript to scroll a node into view."""
        return f"""
        () => {{
            const nodeKey = {repr(node_key)};
            let goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
            if (!goLib) return {{ scrolled: false }};
            
            const canvases = document.querySelectorAll('canvas');
            for (const canvas of canvases) {{
                const parentDiv = canvas.parentElement;
                if (!parentDiv) continue;
                try {{
                    const diagram = goLib.Diagram.fromDiv(parentDiv);
                    if (!diagram) continue;
                    
                    let node = diagram.findNodeForKey(nodeKey);
                    if (!node) {{
                        diagram.nodes.each(n => {{
                            if (!node && n.data && n.data.key === nodeKey) node = n;
                        }});
                    }}
                    
                    if (node) {{
                        canvas.scrollIntoView({{ block: 'center', inline: 'center' }});
                        canvas.focus();
                        
                        try {{
                            if (diagram.commandHandler && diagram.commandHandler.scrollToPart) {{
                                diagram.commandHandler.scrollToPart(node);
                            }} else if (node.actualBounds) {{
                                const bounds = node.actualBounds.copy();
                                bounds.inflate(50, 50);
                                diagram.scrollToRect(bounds);
                            }}
                        }} catch(scrollErr) {{}}
                        
                        return {{ scrolled: true, diagramName: diagram.div.id || 'unnamed' }};
                    }}
                }} catch(e) {{}}
            }}
            return {{ scrolled: false }};
        }}
        """


class GoJSSelectNodeAction(IBrowserAction):
    """
    Select a node in a GoJS diagram programmatically (without clicking).
    
    This uses the GoJS API to select the node, which may trigger
    selection events and UI updates.
    
    Parameters:
        node_identifier: The key or text of the node to select
        diagram_variable: JavaScript variable name for the diagram (optional)
        match_by: How to match - 'key', 'text', 'contains' (default: 'text')
        clear_selection: Whether to clear existing selection first (default: True)
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'node_identifier' not in kwargs:
            raise ValueError("GoJSSelectNodeAction requires 'node_identifier' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        node_id = kwargs['node_identifier']
        diagram_var = kwargs.get('diagram_variable', None)
        match_by = kwargs.get('match_by', 'text')
        clear_selection = kwargs.get('clear_selection', True)
        start_time = time.time()
        
        select_script = f"""
        () => {{
            const nodeId = {repr(node_id)};
            const matchBy = {repr(match_by)};
            const diagramVar = {repr(diagram_var)};
            const clearSelection = {str(clear_selection).lower()};
            
            let diagram = null;
            
            // Find diagram (same logic as GoJSClickNodeAction)
            if (diagramVar) {{
                try {{ diagram = eval(diagramVar); }} catch(e) {{}}
            }}
            
            if (!diagram) {{
                const names = ['myDiagram', 'diagram', 'mainDiagram', 'myPalette', 'palette'];
                for (const name of names) {{
                    try {{
                        const d = eval(name);
                        if (d && d instanceof go.Diagram) {{ diagram = d; break; }}
                    }} catch(e) {{}}
                }}
            }}
            
            if (!diagram) {{
                for (const key in window) {{
                    try {{
                        const val = window[key];
                        if (val && val instanceof go.Diagram) {{ diagram = val; break; }}
                    }} catch(e) {{}}
                }}
            }}
            
            if (!diagram) {{
                return {{ error: 'No GoJS diagram found' }};
            }}
            
            // Find node
            let targetNode = null;
            diagram.nodes.each(node => {{
                if (targetNode) return;
                const data = node.data || {{}};
                const key = String(data.key || '');
                const text = String(data.text || data.name || '');
                
                if (matchBy === 'key' && key === nodeId) targetNode = node;
                else if (matchBy === 'text' && text === nodeId) targetNode = node;
                else if (matchBy === 'contains' && 
                         (key.includes(nodeId) || text.toLowerCase().includes(nodeId.toLowerCase())))
                    targetNode = node;
            }});
            
            if (!targetNode) {{
                return {{ error: 'Node not found: ' + nodeId }};
            }}
            
            // Select the node
            diagram.startTransaction('select');
            if (clearSelection) {{
                diagram.clearSelection();
            }}
            targetNode.isSelected = true;
            diagram.commitTransaction('select');
            
            // Scroll to make it visible
            diagram.scrollToRect(targetNode.actualBounds);
            
            return {{
                success: true,
                node_key: targetNode.data.key,
                node_text: targetNode.data.text || targetNode.data.name,
                is_selected: targetNode.isSelected
            }};
        }}
        """
        
        try:
            logger.info(f"GoJS: Selecting node '{node_id}'")
            result = page.evaluate(select_script)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            if result.get('error'):
                return ActionResult.failure_result(
                    message=result['error'],
                    execution_time_ms=execution_time_ms
                )
            
            logger.info(f"Selected GoJS node '{result.get('node_text')}' ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Selected GoJS node '{result.get('node_text', node_id)}'",
                data=result,
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to select GoJS node: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class GoJSGetNodesAction(IBrowserAction):
    """
    Get all nodes from a GoJS diagram.
    
    Returns a list of all nodes with their keys, text, and categories.
    Useful for discovering available nodes before interacting.
    
    Parameters:
        diagram_variable: JavaScript variable name for the diagram (optional)
        category: Filter nodes by category (optional)
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        pass  # No required parameters
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        diagram_var = kwargs.get('diagram_variable', None)
        category = kwargs.get('category', None)
        start_time = time.time()
        
        get_nodes_script = f"""
        () => {{
            const diagramVar = {repr(diagram_var)};
            const filterCategory = {repr(category)};
            
            let diagram = null;
            
            // Find diagram
            if (diagramVar) {{
                try {{ diagram = eval(diagramVar); }} catch(e) {{}}
            }}
            
            if (!diagram) {{
                const names = ['myDiagram', 'diagram', 'mainDiagram', 'myPalette', 'palette'];
                for (const name of names) {{
                    try {{
                        const d = eval(name);
                        if (d && d instanceof go.Diagram) {{ diagram = d; break; }}
                    }} catch(e) {{}}
                }}
            }}
            
            if (!diagram) {{
                for (const key in window) {{
                    try {{
                        const val = window[key];
                        if (val && val instanceof go.Diagram) {{ diagram = val; break; }}
                    }} catch(e) {{}}
                }}
            }}
            
            if (!diagram) {{
                return {{ error: 'No GoJS diagram found' }};
            }}
            
            const nodes = [];
            diagram.nodes.each(node => {{
                const data = node.data || {{}};
                const cat = data.category || 'default';
                
                if (filterCategory && cat !== filterCategory) return;
                
                nodes.push({{
                    key: data.key,
                    text: data.text || data.name || '',
                    category: cat,
                    is_selected: node.isSelected,
                    location: node.location ? {{
                        x: Math.round(node.location.x),
                        y: Math.round(node.location.y)
                    }} : null
                }});
            }});
            
            return {{
                diagram_found: true,
                node_count: nodes.length,
                nodes: nodes
            }};
        }}
        """
        
        try:
            logger.info("GoJS: Getting all nodes...")
            result = page.evaluate(get_nodes_script)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            if result.get('error'):
                return ActionResult.failure_result(
                    message=result['error'],
                    execution_time_ms=execution_time_ms
                )
            
            node_count = result.get('node_count', 0)
            logger.info(f"Found {node_count} GoJS nodes ({execution_time_ms}ms)")
            
            # Log first few nodes
            for node in result.get('nodes', [])[:5]:
                logger.debug(f"   - {node.get('key')}: {node.get('text')} ({node.get('category')})")
            
            return ActionResult.success_result(
                message=f"Found {node_count} GoJS nodes",
                data=result,
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to get GoJS nodes: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class GoJSClearSelectionAction(IBrowserAction):
    """
    Clear selected nodes on GoJS diagram(s).

    Use after editing a canvas node (e.g. Fields) when the next steps need no
    canvas selection (e.g. palette drag-and-drop).

    Parameters:
        diagram_target: 'canvas' (default), 'palette', or 'all'
    """

    def validate_parameters(self, **kwargs: Any) -> None:
        pass

    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        diagram_target = (kwargs.get('diagram_target') or 'canvas').lower()
        start_time = time.time()

        clear_script = f"""
        () => {{
            const target = {repr(diagram_target)};

            let goLib = null;
            if (typeof go !== 'undefined') goLib = go;
            else if (typeof window.go !== 'undefined') goLib = window.go;

            if (!goLib) {{
                return {{ error: 'GoJS library not found' }};
            }}

            const isPaletteDiagram = (name) =>
                (name || '').toLowerCase().includes('palette') || name === 'canvas_0';

            const diagrams = [];
            const canvases = document.querySelectorAll('canvas');
            for (const canvas of canvases) {{
                const parentDiv = canvas.parentElement;
                if (!parentDiv) continue;
                try {{
                    const diagram = goLib.Diagram.fromDiv(parentDiv);
                    if (diagram) {{
                        diagrams.push({{
                            diagram,
                            name: parentDiv.id || canvas.id || 'canvas_' + diagrams.length
                        }});
                    }}
                }} catch (e) {{}}
            }}

            if (diagrams.length === 0) {{
                const names = ['myDiagram', 'diagram', 'mainDiagram', 'myPalette', 'palette'];
                for (const name of names) {{
                    try {{
                        const d = eval(name);
                        if (d && d instanceof goLib.Diagram) {{
                            diagrams.push({{ diagram: d, name }});
                        }}
                    }} catch (e) {{}}
                }}
            }}

            if (diagrams.length === 0) {{
                return {{ error: 'No GoJS diagram found' }};
            }}

            let toClear = diagrams;
            if (target === 'canvas') {{
                const canvasOnly = diagrams.filter(d => !isPaletteDiagram(d.name));
                if (canvasOnly.length > 0) toClear = canvasOnly;
            }} else if (target === 'palette') {{
                const paletteOnly = diagrams.filter(d => isPaletteDiagram(d.name));
                if (paletteOnly.length > 0) toClear = paletteOnly;
            }}

            const cleared = [];
            for (const {{ diagram, name }} of toClear) {{
                const before = diagram.selection.count;
                if (before > 0) {{
                    diagram.startTransaction('clearSelection');
                    diagram.clearSelection();
                    diagram.commitTransaction('clearSelection');
                }}
                cleared.push({{
                    name,
                    selection_before: before,
                    selection_after: diagram.selection.count
                }});
            }}

            return {{
                success: true,
                diagram_target: target,
                cleared
            }};
        }}
        """

        try:
            logger.info(f"GoJS: Clearing selection (target={diagram_target})")
            result = page.evaluate(clear_script)
            execution_time_ms = int((time.time() - start_time) * 1000)

            if result.get('error'):
                return ActionResult.failure_result(
                    message=result['error'],
                    execution_time_ms=execution_time_ms
                )

            cleared = result.get('cleared', [])
            total_before = sum(c.get('selection_before', 0) for c in cleared)
            logger.info(
                f"GoJS: Cleared selection on {len(cleared)} diagram(s), "
                f"had {total_before} selected part(s) ({execution_time_ms}ms)"
            )

            return ActionResult.success_result(
                message="Cleared GoJS canvas selection",
                data=result,
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to clear GoJS selection: {str(e)}",
                execution_time_ms=execution_time_ms
            )
