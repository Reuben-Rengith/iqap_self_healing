"""
Base LLM Provider

Contains shared logic for all LLM providers.
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional
from abc import abstractmethod

from ..interfaces import ILLMProvider, LLMResponse
from ..prompts import TestGenerationPrompts


logger = logging.getLogger(__name__)


# =============================================================================
# NATURAL LANGUAGE SELECTOR OVERRIDES
# =============================================================================
# These mappings ensure that common natural language instructions
# ALWAYS get the correct selector, regardless of what the LLM picks.
# This fixes issues where the DOM scraper misses elements or the LLM
# picks similar-looking but incorrect selectors.
# =============================================================================

# Modeling page: dismiss any in-app banner that follows SAP's *-banner-cancel naming.
# Covers python-executor-version, function-layout, and future banners without code changes.
MODELING_PAGE_BANNER_CANCEL_SELECTOR = "[data-test-id$='-banner-cancel']"

# Explicit selectors kept for targeted overrides / documentation
PYTHON_EXECUTOR_BANNER_CANCEL_SELECTOR = "[data-test-id='python-executor-version-banner-cancel']"
FUNCTION_LAYOUT_BANNER_CANCEL_SELECTOR = "[data-test-id='function-layout-banner-cancel']"

NATURAL_LANGUAGE_SELECTOR_OVERRIDES = {
    # Inspector/Properties Panel - multiple natural language variations
    "inspector panel button": "[data-test-id='inspector-expand-button']",
    "inspector expand button": "[data-test-id='inspector-expand-button']",
    "inspector panel": "[data-test-id='inspector-expand-button']",
    "inspector button": "[data-test-id='inspector-expand-button']",
    "properties panel button": "[data-test-id='inspector-expand-button']",
    "properties panel": "[data-test-id='inspector-expand-button']",
    "properties button": "[data-test-id='inspector-expand-button']",
    "open inspector": "[data-test-id='inspector-expand-button']",
    "expand inspector": "[data-test-id='inspector-expand-button']",
    
    # ==========================================================================
    # AG-GRID FORM DIALOG INPUT FIELDS (for Add Row popup)
    # ==========================================================================
    # These are input fields in the MUI Dialog that opens when adding a row
    # They use data-test-id="ag-grid-row-form-{FIELD_CODE}" format
    # ==========================================================================
    "product code field": "[data-test-id='ag-grid-row-form-CH_PCODE']",
    "product code input": "[data-test-id='ag-grid-row-form-CH_PCODE']",
    "in product code field": "[data-test-id='ag-grid-row-form-CH_PCODE']",
    "enter product code": "[data-test-id='ag-grid-row-form-CH_PCODE']",
    "product field": "[data-test-id='ag-grid-row-form-CH_PROD']",
    "product input": "[data-test-id='ag-grid-row-form-CH_PROD']",
    "product name field": "[data-test-id='ag-grid-row-form-CH_PROD']",
    "in product field": "[data-test-id='ag-grid-row-form-CH_PROD']",
    # NOTE: Generic "name field" is NOT listed here — it maps to inspector field-input.
    # AG-Grid Manage Data dialogs use product/price/currency-specific phrases only.
    "price field": "[data-test-id='ag-grid-row-form-KF_PRICE']",
    "price input": "[data-test-id='ag-grid-row-form-KF_PRICE']",
    "in price field": "[data-test-id='ag-grid-row-form-KF_PRICE']",
    "enter price": "[data-test-id='ag-grid-row-form-KF_PRICE']",
    "currency field": "[data-test-id='ag-grid-row-form-UN_CURR']",
    "currency input": "[data-test-id='ag-grid-row-form-UN_CURR']",
    "in currency field": "[data-test-id='ag-grid-row-form-UN_CURR']",
    "enter currency": "[data-test-id='ag-grid-row-form-UN_CURR']",
    
    # Multiselect checkbox items - ensure correct title selectors
    # NOTE: Keep "product code" LAST so more specific overrides above take precedence
    "request order checkbox": "[title='Request Order']",
    "request order": "[title='Request Order']",
    "material code checkbox": "[title='Material Code']",
    "material code": "[title='Material Code']",
    "product code checkbox": "[title='Product Code']",
    "show inspector": "[data-test-id='inspector-expand-button']",
    "open properties": "[data-test-id='inspector-expand-button']",
    "expand properties": "[data-test-id='inspector-expand-button']",
    "show properties": "[data-test-id='inspector-expand-button']",
    
    # Edit Calculation button/link - LLM often generates wrong selectors like
    # "a >> text='Edit Calculation'" or includes Unicode icon chars. Force simple text match.
    "edit calculation": "text='Edit Calculation'",
    "pencil icon": "text='Edit Calculation'",
    "pencil icon which is having text": "text='Edit Calculation'",
    
    # ==========================================================================
    # INSPECTOR PANEL INPUT FIELDS (CRITICAL - PREVENT HALLUCINATION)
    # ==========================================================================
    # The Name field uses [data-test-id='field-input'], NOT 'inspector-name-input'!
    # This is a VERY common AI hallucination that causes test failures.
    # ==========================================================================
    
    # ==========================================================================
    # FUNCTION ID FIELD (SAP PAPM expander panel) - MUST BE CHECKED BEFORE "id field"!
    # ==========================================================================
    # The function ID field uses [data-test-id='fid-input'], NOT 'field-input'!
    # This is different from the inspector panel Name/ID field.
    # ==========================================================================
    "function id field": "[data-test-id='fid-input']",
    "in the function id field": "[data-test-id='fid-input']",
    "in function id field": "[data-test-id='fid-input']",
    "the function id field": "[data-test-id='fid-input']",
    "fid field": "[data-test-id='fid-input']",
    "in fid field": "[data-test-id='fid-input']",
    # Rule ID field - in PaPM inspector, when a rule node is selected,
    # the field has title="Rule" and an EMPTY data-test-id.
    # Must use input[title='Rule'] as the selector.
    "rule id": "input[title='Rule']",
    "as rule id": "input[title='Rule']",
    "in rule id": "input[title='Rule']",
    "rule id field": "input[title='Rule']",
    "in the rule id field": "input[title='Rule']",
    "in rule id field": "input[title='Rule']",
    
    # Function description field (same as inspector description)
    "function description field": "[data-test-id='inspector-description-input']",
    "in the function description field": "[data-test-id='inspector-description-input']",
    "in function description field": "[data-test-id='inspector-description-input']",
    "the function description field": "[data-test-id='inspector-description-input']",
    
    # ==========================================================================
    # INSPECTOR PANEL NAME/ID FIELD (for characteristic/field naming)
    # ==========================================================================
    "name field": "[data-test-id='field-input']",
    "name input": "[data-test-id='field-input']",
    "in name field": "[data-test-id='field-input']",
    "in the name field": "[data-test-id='field-input']",
    "enter name": "[data-test-id='field-input']",
    "in the name field in inspector": "[data-test-id='field-input']",
    "name field in inspector": "[data-test-id='field-input']",
    "in the name field in the inspector": "[data-test-id='field-input']",
    "technical name": "[data-test-id='field-input']",
    "field name": "[data-test-id='field-input']",
    "characteristic name": "[data-test-id='field-input']",
    "id field": "[data-test-id='field-input']",
    
    # Description field - maps to inspector-description-input
    "in the description field": "[data-test-id='inspector-description-input']",
    "in description field": "[data-test-id='inspector-description-input']",
    "the description field": "[data-test-id='inspector-description-input']",
    "description field": "[data-test-id='inspector-description-input']",
    "in description": "[data-test-id='inspector-description-input']",
    
    # Palette Panel - CRITICAL: "Click on Palette" should use palette-expand-button!
    "click on 'palette'": "[data-test-id='palette-expand-button']",
    "click on palette": "[data-test-id='palette-expand-button']",
    "click palette": "[data-test-id='palette-expand-button']",
    "palette panel button": "[data-test-id='palette-expand-button']",
    "palette expand button": "[data-test-id='palette-expand-button']",
    "open palette": "[data-test-id='palette-expand-button']",
    "expand palette": "[data-test-id='palette-expand-button']",
    "show palette": "[data-test-id='palette-expand-button']",
    
    # Search Panel
    "search panel button": "[data-test-id='search-expand-button']",
    "search expand button": "[data-test-id='search-expand-button']",
    "open search panel": "[data-test-id='search-expand-button']",
    "expand search panel": "[data-test-id='search-expand-button']",
    
    # Common toolbar buttons
    "save button": "[data-test-id='save-btn']",
    "refresh button": "[data-test-id='refresh-btn']",
    "undo button": "[data-test-id='undo-btn']",
    "redo button": "[data-test-id='redo-btn']",
    "delete button": "[data-test-id='delete-btn']",
    "cut button": "[data-test-id='cut-btn']",
    "copy button": "[data-test-id='copy-btn']",
    "paste button": "[data-test-id='paste-btn']",
    "activate button": "[data-test-id='activate-btn']",
    "save and activate": "[data-test-id='activate-btn']",
    "run button": "[data-test-id='run-btn']",
    "manage data button": "[data-test-id='manage-data-btn']",
    "visualize button": "[data-test-id='visualize-btn']",
    "erase data button": "[data-test-id='erase-btn']",
    "messages button": "[data-test-id='messages-btn']",
    "historize button": "[data-test-id='historize-btn']",
    
    # ==========================================================================
    # BANNER/NOTIFICATION CLOSE BUTTONS
    # ==========================================================================
    # Three banner types in the app:
    #
    # 1. SAP Help4 Info Bar (orange, after login)
    #    - .help4-control-infobar button.help4-close
    #
    # 2. Python executor version banner (blue info, modeling page)
    #    - [data-test-id='python-executor-version-banner-cancel']
    #    - Text: "Remote Function Adapter Python implementation..."
    #
    # 3. Function layout banner (blue/gray, modeling page)
    #    - [data-test-id='function-layout-banner-cancel']
    #    - Text: "Input, Signature, Checks will be moved..."
    #
    # Generic "announcement banner" on modeling → MODELING_PAGE_BANNER_CANCEL_SELECTOR
    # ==========================================================================
    
    # Python executor version banner (modeling page - blue info banner)
    "python executor banner": PYTHON_EXECUTOR_BANNER_CANCEL_SELECTOR,
    "python executor version banner": PYTHON_EXECUTOR_BANNER_CANCEL_SELECTOR,
    "remote function adapter": PYTHON_EXECUTOR_BANNER_CANCEL_SELECTOR,
    "python banner": PYTHON_EXECUTOR_BANNER_CANCEL_SELECTOR,
    "close python banner": PYTHON_EXECUTOR_BANNER_CANCEL_SELECTOR,
    
    # Function Layout Banner (specific wording — the older "announcement" about layout changes)
    "function layout banner": FUNCTION_LAYOUT_BANNER_CANCEL_SELECTOR,
    "function banner": FUNCTION_LAYOUT_BANNER_CANCEL_SELECTOR,
    "layout banner": FUNCTION_LAYOUT_BANNER_CANCEL_SELECTOR,
    "close function banner": FUNCTION_LAYOUT_BANNER_CANCEL_SELECTOR,
    "close layout banner": FUNCTION_LAYOUT_BANNER_CANCEL_SELECTOR,
    "dismiss function banner": FUNCTION_LAYOUT_BANNER_CANCEL_SELECTOR,
    "input, signature, checks": FUNCTION_LAYOUT_BANNER_CANCEL_SELECTOR,
    
    # Modeling page — generic announcement / blue banner (try all known cancel buttons)
    "modeling banner": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "modeling page banner": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "close modeling banner": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "dismiss modeling banner": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "blue banner": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "announcement banner": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "close announcement bar": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "announcement bar": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "close announcement banner": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "close announcement bar if any": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    "close announcement banner if present": MODELING_PAGE_BANNER_CANCEL_SELECTOR,
    
    # SAP Help4 Info Bar (Login page - orange banner)
    "info bar": ".help4-control-infobar button.help4-close",
    "help banner": ".help4-control-infobar button.help4-close",
    "orange banner": ".help4-control-infobar button.help4-close",
    "login banner": ".help4-control-infobar button.help4-close",
    "close info bar": ".help4-control-infobar button.help4-close",
    "close help banner": ".help4-control-infobar button.help4-close",
    "dismiss info bar": ".help4-control-infobar button.help4-close",
    
    # ==========================================================================
    # MULTISELECT DROPDOWN BUTTONS (SAP PAPM expander panels)
    # ==========================================================================
    # IMPORTANT: Users may write "drop down" (two words) or "dropdown" (one word).
    # Both variants must be covered. Also, phrases like "X drop down in the inspector panel"
    # must match the DROPDOWN selector, NOT the inspector-expand-button.
    # Longer patterns take priority (sorted by length), so combined patterns must be listed.
    # ==========================================================================
    
    # Combined patterns (longest first - these MUST take priority over "inspector panel")
    "selection fields drop down in the inspector panel": "[data-test-id='multi-select-dropdown-button']",
    "selection fields dropdown in the inspector panel": "[data-test-id='multi-select-dropdown-button']",
    "fields drop down in the inspector panel": "[data-test-id='multi-select-dropdown-button']",
    "fields dropdown in the inspector panel": "[data-test-id='multi-select-dropdown-button']",
    "drop down in the inspector panel": "[data-test-id='multi-select-dropdown-button']",
    "dropdown in the inspector panel": "[data-test-id='multi-select-dropdown-button']",
    "drop down in the inspector": "[data-test-id='multi-select-dropdown-button']",
    "dropdown in the inspector": "[data-test-id='multi-select-dropdown-button']",
    "drop down in inspector panel": "[data-test-id='multi-select-dropdown-button']",
    "dropdown in inspector panel": "[data-test-id='multi-select-dropdown-button']",
    
    # Selection Fields specific patterns
    "selection fields drop down": "[data-test-id='multi-select-dropdown-button']",
    "selection fields dropdown": "[data-test-id='multi-select-dropdown-button']",
    "'selection fields' drop down": "[data-test-id='multi-select-dropdown-button']",
    "'selection fields' dropdown": "[data-test-id='multi-select-dropdown-button']",
    "click selection fields": "[data-test-id='multi-select-dropdown-button']",
    
    # General dropdown patterns (with both "dropdown" and "drop down" variants)
    "fields dropdown": "[data-test-id='multi-select-dropdown-button']",
    "fields drop down": "[data-test-id='multi-select-dropdown-button']",
    "fields dropdown button": "[data-test-id='multi-select-dropdown-button']",
    "fields drop down button": "[data-test-id='multi-select-dropdown-button']",
    "click on the fields dropdown": "[data-test-id='multi-select-dropdown-button']",
    "click on the fields drop down": "[data-test-id='multi-select-dropdown-button']",
    "click fields dropdown": "[data-test-id='multi-select-dropdown-button']",
    "click fields drop down": "[data-test-id='multi-select-dropdown-button']",
    "the fields dropdown button in expander": "[data-test-id='multi-select-dropdown-button']",
    "the fields drop down button in expander": "[data-test-id='multi-select-dropdown-button']",

    # MUI property dropdowns in inspector (Input Function, Output Function, etc.)
    "input function dropdown button in expander": "text=Input Function",
    "input function drop down button in expander": "text=Input Function",
    "input function dropdown in expander": "text=Input Function",
    "input function drop down in expander": "text=Input Function",
    "'input function' dropdown button": "text=Input Function",
    "click on the 'input function' dropdown": "text=Input Function",
    "output function dropdown button in expander": "text=Output Function",
    "output function dropdown in expander": "text=Output Function",
}


def _is_dialog_form_selector(selector: str) -> bool:
    """Check if a selector targets a dialog form field (should never be overridden)."""
    if not selector:
        return False
    dialog_indicators = [
        "input[name=",
        "create-env-dialog",
        "create-node-dialog",
        "ag-grid-row-form",
        ".MuiDialog",
        "MuiDialogActions",
    ]
    return any(ind in selector for ind in dialog_indicators)


def _description_refers_to_dialog_field(description: str) -> bool:
    """Check if the description refers to a dialog-specific field (Environment ID, Version, Node ID, etc.)."""
    if not description:
        return False
    desc_lower = description.lower()
    dialog_field_keywords = [
        "environment id",
        "env id",
        "node id",
        "version field",
        "in the version",
        "in version",
        # AG-Grid Manage Data add-row popup (Product Table) — UI phrases only
        "product code field",
        "product name field",
        "product field",
        "price field",
        "currency field",
        "ag-grid-row-form",
        "manage data",
        "product table",
    ]
    if any(kw in desc_lower for kw in dialog_field_keywords):
        return True
    dialog_context_keywords = [
        "dialog",
        "popup",
        "modal",
        "form field",
        "submit the form",
        "row option",
        "save'",
        "save in",
    ]
    return any(kw in desc_lower for kw in dialog_context_keywords)


def _is_ag_grid_row_dialog_context(description: str) -> bool:
    """Manage Data add-row popup: name/price/currency use ag-grid-row-form-* selectors."""
    if not description:
        return False
    desc_lower = description.lower()
    # UI/context phrases only — do NOT include field codes (CH_PCODE, CH_PROD, etc.)
    # because modelling instructions use the same codes in inspector Name fields.
    ag_grid_field_hints = [
        "product code field",
        "in product code field",
        "enter product code",
        "product name field",
        "product field",
        "in product field",
        "price field",
        "in price field",
        "enter price",
        "currency field",
        "in currency field",
        "enter currency",
        "manage data",
        "add row",
        "row option",
        "product table",
        "ag-grid-row-form",
        "p000",
    ]
    if any(h in desc_lower for h in ag_grid_field_hints):
        return True
    if any(h in desc_lower for h in ("popup", "dialog", "modal")) and any(
        h in desc_lower for h in ("product", "price", "currency", "row")
    ):
        return True
    return False


def _is_ag_grid_selector_override(override_selector: str) -> bool:
    return bool(override_selector and "ag-grid-row-form" in override_selector)


def _ag_grid_selector_for_field_value(value: str) -> Optional[str]:
    """Build ag-grid-row-form selector from a field code value (e.g. CH_PROD)."""
    code = (value or "").strip().upper()
    if re.fullmatch(r"[A-Z][A-Z0-9_]*", code):
        return f"[data-test-id='ag-grid-row-form-{code}']"
    return None


def _ag_grid_selector_overrides() -> Dict[str, str]:
    """Subset of overrides that target ag-grid-row-form-* (Add Row dialog only)."""
    return {
        k: v
        for k, v in NATURAL_LANGUAGE_SELECTOR_OVERRIDES.items()
        if "ag-grid-row-form" in v
    }


def apply_natural_language_selector_override(
    description: str,
    current_selector: str,
    value: Optional[str] = None,
) -> str:
    """
    Apply natural language selector override if the description matches a known pattern.
    
    This function ensures that natural language instructions like "Click the inspector panel button"
    ALWAYS get the correct selector, even if the LLM picked a different one.
    
    IMPORTANT: Never overrides selectors that target dialog form fields (input[name=...],
    create-env-dialog, create-node-dialog, etc.) since these are already correct and
    specific to the dialog context.
    
    Args:
        description: The step description (natural language)
        current_selector: The selector generated by the LLM
        
    Returns:
        Corrected selector if a match is found, otherwise the original selector
    """
    if not description:
        return current_selector

    desc_lower = description.lower()

    # Inspector panel expand/toggle buttons must not be used for field dropdowns.
    # LLMs often pick expand-btn for "Input Function dropdown" — route to MUI label click.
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
    if current_selector and any(token in current_selector.lower() for token in inspector_toggle_tokens):
        if any(token in desc_lower for token in dropdown_field_tokens):
            if not any(phrase in desc_lower for phrase in inspector_panel_phrases):
                if "input function" in desc_lower:
                    logger.info(
                        "SELECTOR OVERRIDE: Input Function dropdown mis-mapped to inspector toggle; "
                        "using text=Input Function"
                    )
                    return "text=Input Function"
                if "output function" in desc_lower:
                    logger.info(
                        "SELECTOR OVERRIDE: Output Function dropdown mis-mapped to inspector toggle; "
                        "using text=Output Function"
                    )
                    return "text=Output Function"

    ag_grid_context = _is_ag_grid_row_dialog_context(description)

    # Modelling canvas inspector: "Type CH_* in Name field" always uses field-input
    if (
        current_selector
        and "field-input" in current_selector
        and not ag_grid_context
    ):
        desc_lower = description.lower()
        if "name field" in desc_lower or "in name field" in desc_lower:
            return current_selector

    # AG-Grid row dialog only: map field-input + field code when UI context is explicit
    if (
        ag_grid_context
        and value
        and current_selector
        and "field-input" in current_selector
    ):
        ag_sel = _ag_grid_selector_for_field_value(value)
        if ag_sel:
            logger.info(
                f"AG-GRID VALUE FIX: field code '{value}' → '{ag_sel}' "
                f"(was inspector field-input)"
            )
            return ag_sel

    # CRITICAL: Never override dialog form field selectors.
    # The LLM picks correct selectors like input[name='envId'] for dialog fields,
    # but generic overrides like "id field" → [data-test-id='field-input'] would
    # replace them with inspector panel selectors that don't exist in dialogs.
    if _is_dialog_form_selector(current_selector):
        logger.debug(
            f"SELECTOR PRESERVED: Dialog form selector '{current_selector}' - not overriding"
        )
        return current_selector
    
    if _description_refers_to_dialog_field(description):
        # Wrong inspector selector while filling an AG-Grid row dialog — fix it
        if ag_grid_context and current_selector and "field-input" in current_selector:
            ag_grid_patterns = sorted(_ag_grid_selector_overrides().keys(), key=len, reverse=True)
            desc_lower = description.lower()
            for pattern in ag_grid_patterns:
                if pattern in desc_lower:
                    fixed = _ag_grid_selector_overrides()[pattern]
                    logger.info(
                        f"AG-GRID DIALOG FIX: '{pattern}' → '{fixed}' "
                        f"(was inspector field-input)"
                    )
                    return fixed
        elif not ag_grid_context:
            logger.debug(
                f"SELECTOR PRESERVED: Description refers to dialog field - keeping '{current_selector}'"
            )
            return current_selector

    # AG-Grid add-row dialog: apply ag-grid mappings before generic inspector patterns
    if ag_grid_context:
        desc_lower = description.lower()
        for pattern in sorted(_ag_grid_selector_overrides().keys(), key=len, reverse=True):
            if pattern in desc_lower:
                fixed = _ag_grid_selector_overrides()[pattern]
                if current_selector != fixed:
                    logger.info(
                        f"AG-GRID OVERRIDE: '{pattern}' → '{fixed}' "
                        f"(was '{current_selector}')"
                    )
                return fixed
    
    # FIX: Don't override if AI already picked a data-test-id selector
    # data-test-id is the BEST selector type (stable, reliable, test-specific)
    # Overriding it with [title='...'] would be a downgrade
    if current_selector and 'data-test-id=' in current_selector:
        # Special case: AG-Grid row form inputs should NEVER be overridden
        # These are the most reliable selectors for dialog form fields
        if 'ag-grid-row-form' in current_selector:
            logger.debug(
                f"SELECTOR PRESERVED: AI picked AG-Grid form selector '{current_selector}' - not overriding"
            )
            return current_selector
        
        # For other data-test-id selectors, only override if the override is also a data-test-id
        # This prevents downgrading from data-test-id to title selectors
        desc_lower = description.lower()
        sorted_patterns = sorted(NATURAL_LANGUAGE_SELECTOR_OVERRIDES.keys(), key=len, reverse=True)
        
        for pattern in sorted_patterns:
            if pattern in desc_lower:
                correct_selector = NATURAL_LANGUAGE_SELECTOR_OVERRIDES[pattern]
                if _is_ag_grid_selector_override(correct_selector) and not ag_grid_context:
                    continue
                # Only override if the new selector is also a data-test-id (same quality)
                if 'data-test-id=' in correct_selector:
                    if current_selector != correct_selector:
                        logger.info(
                            f"SELECTOR OVERRIDE: '{pattern}' detected. "
                            f"Upgrading from '{current_selector}' to '{correct_selector}'"
                        )
                    return correct_selector
                else:
                    # Don't downgrade from data-test-id to title/other selectors
                    logger.debug(
                        f"SELECTOR PRESERVED: AI picked data-test-id selector '{current_selector}' - "
                        f"not overriding with '{correct_selector}'"
                    )
                    return current_selector
        
        return current_selector
    
    desc_lower = description.lower()
    
    # Check for exact matches first (longer patterns first for priority)
    sorted_patterns = sorted(NATURAL_LANGUAGE_SELECTOR_OVERRIDES.keys(), key=len, reverse=True)
    
    for pattern in sorted_patterns:
        if pattern in desc_lower:
            correct_selector = NATURAL_LANGUAGE_SELECTOR_OVERRIDES[pattern]
            if _is_ag_grid_selector_override(correct_selector) and not ag_grid_context:
                continue
            if current_selector != correct_selector:
                logger.info(
                    f"SELECTOR OVERRIDE: '{pattern}' detected in description. "
                    f"Changing selector from '{current_selector}' to '{correct_selector}'"
                )
            return correct_selector
    
    return current_selector


class BaseLLMProvider(ILLMProvider):
    """
    Base class with common logic for all LLM providers.
    
    Provides:
    - Prompt generation
    - Response parsing
    - Error handling
    - Logging
    
    Subclasses only need to implement the API-specific methods.
    """
    
    def __init__(self):
        """Initialize base provider."""
        self.prompts = TestGenerationPrompts()
        logger.info(f"Initialized {self.get_provider_name()} provider")
    
    def _create_system_prompt(self, page_elements: Dict[str, Any] = None, prompt: str = None) -> str:
        """
        Create system prompt for test generation.
        
        Args:
            page_elements: Optional page elements to include
            prompt: User's test instruction (used to detect prescriptive vs exploratory mode)
            
        Returns:
            System prompt string
        """
        return self.prompts.create_system_prompt(page_elements, prompt)
    
    def _validate_selectors_against_dom(self, steps: List[Dict[str, Any]], page_elements: Dict[str, Any]) -> List[str]:
        """
        Validate that all selectors in steps actually exist in scraped page elements.
        
        Args:
            steps: List of test steps with selectors
            page_elements: Scraped DOM elements
            
        Returns:
            List of hallucinated selectors (selectors not found in page elements)
        """
        if not page_elements or not page_elements.get("elements"):
            return []
        
        # Extract all available selectors from scraped elements
        elements = page_elements.get("elements", {})
        available_selectors = set()
        
        # Keep track of text content and their element types for stricter validation
        text_to_element_type = {}  # Maps text content to set of valid element types
        
        # Collect input selectors
        for inp in elements.get("inputs", []):
            if inp.get("selector"):
                available_selectors.add(inp["selector"])
                # Also add ID without # prefix for matching
                if inp.get("id"):
                    available_selectors.add(f"#{inp['id']}")
        
        # Collect button selectors and track their text
        for btn in elements.get("buttons", []):
            if btn.get("selector"):
                available_selectors.add(btn["selector"])
                if btn.get("id"):
                    available_selectors.add(f"#{btn['id']}")
                # Track text content for buttons
                if btn.get("text"):
                    text = btn["text"].strip()
                    if text:
                        if text not in text_to_element_type:
                            text_to_element_type[text] = set()
                        text_to_element_type[text].add("button")
        
        # Collect link selectors and track their text
        for link in elements.get("links", []):
            if link.get("selector"):
                available_selectors.add(link["selector"])
                # Track text content for links
                if link.get("text"):
                    text = link["text"].strip()
                    if text:
                        if text not in text_to_element_type:
                            text_to_element_type[text] = set()
                        text_to_element_type[text].add("a")
        
        # Collect select selectors
        for select in elements.get("selects", []):
            if select.get("selector"):
                available_selectors.add(select["selector"])
        
        logger.debug(f"Available selectors from DOM: {list(available_selectors)[:10]}")
        
        # Check each step's selector
        hallucinated = []
        for step in steps:
            selector = step.get("selector")
            action = step.get("action")
            
            # Skip steps that don't need selectors
            if not selector or action in ["goto", "wait_time", "assert_url", "reload", "back", "forward"]:
                continue
            
            # Check if selector exists in available set
            # Handle various selector formats
            found = False
            if selector in available_selectors:
                found = True
            # Check if it's a text selector - but validate element type!
            elif "text=" in selector or "text/" in selector:
                # Extract element type and text content from selector
                # Formats: 'button >> text="Login"', 'a >> text="Sign In"', etc.
                # Try to extract element type and text
                element_type_match = re.match(r'^(\w+)\s*>>', selector)
                text_match = re.search(r'text[=/]"([^"]+)"', selector)
                
                if element_type_match and text_match:
                    element_type = element_type_match.group(1).lower()  # 'button', 'a', 'input', etc.
                    text_content = text_match.group(1).strip()
                    
                    # Check if this text exists with the correct element type
                    if text_content in text_to_element_type:
                        valid_types = text_to_element_type[text_content]
                        if element_type in valid_types:
                            found = True
                            logger.debug(f"Text selector validated: {selector}")
                        else:
                            # Wrong element type! This is a hallucination
                            logger.warning(
                                f"WRONG ELEMENT TYPE: selector '{selector}' uses '{element_type}' "
                                f"but text '{text_content}' is available only as: {', '.join(valid_types)}"
                            )
                            found = False
                    else:
                        # Text not found in any element - but might be dynamic content
                        # Allow it with a warning
                        logger.warning(f"Text '{text_content}' not found in scraped elements - allowing but might fail")
                        found = True
                else:
                    # Can't parse - allow it (fallback to old behavior)
                    found = True
            # Check partial matches for complex selectors
            elif any(avail in selector or selector in avail for avail in available_selectors):
                found = True
            
            if not found:
                hallucinated.append(selector)
                logger.warning(f"Selector '{selector}' not found in scraped elements")
        
        return hallucinated
    
    def _auto_fix_wrong_element_types(self, steps: List[Dict[str, Any]], page_elements: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Auto-fix selectors that use wrong element types.
        
        Example: Changes 'a >> text="Insurance"' to 'button >> text="Insurance"'
        when Insurance is actually a button on the page.
        
        Args:
            steps: List of test steps with selectors
            page_elements: Scraped DOM elements
            
        Returns:
            Fixed list of steps with corrected selectors
        """
        if not page_elements or not page_elements.get("elements"):
            return steps
        
        elements = page_elements.get("elements", {})
        
        # Build a mapping of text content to correct element types
        text_to_element_type = {}
        
        # Map button texts
        for btn in elements.get("buttons", []):
            if btn.get("text"):
                text = btn["text"].strip()
                if text:
                    text_to_element_type[text] = {
                        "type": "button",
                        "selector": btn.get("selector")
                    }
        
        # Map link texts
        for link in elements.get("links", []):
            if link.get("text"):
                text = link["text"].strip()
                if text:
                    # Only add if not already mapped to button (buttons take priority)
                    if text not in text_to_element_type:
                        text_to_element_type[text] = {
                            "type": "a",
                            "selector": link.get("selector")
                        }
        
        fixed_count = 0
        
        # Fix each step
        for step in steps:
            selector = step.get("selector")
            if not selector or "text=" not in selector:
                continue
            
            # Extract element type and text from selector
            element_type_match = re.match(r'^(\w+)\s*>>', selector)
            text_match = re.search(r'text[=/]"([^"]+)"', selector)
            
            if element_type_match and text_match:
                current_element_type = element_type_match.group(1).lower()
                text_content = text_match.group(1).strip()
                
                # Check if we have the correct element type for this text
                if text_content in text_to_element_type:
                    correct_type = text_to_element_type[text_content]["type"]
                    correct_selector = text_to_element_type[text_content]["selector"]
                    
                    if current_element_type != correct_type:
                        # Fix the selector!
                        old_selector = selector
                        step["selector"] = correct_selector
                        
                        fixed_count += 1
                        logger.warning(
                            f"AUTO-FIX: Changed selector from '{old_selector}' to '{correct_selector}' "
                            f"('{text_content}' is a {correct_type}, not {current_element_type})"
                        )
        
        if fixed_count > 0:
            logger.info(f"Auto-fixed {fixed_count} selector(s) with wrong element types")
        
        return steps
    
    def _apply_natural_language_overrides(self, steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Apply natural language selector overrides to all steps.
        
        This ensures that common natural language instructions like "Click the inspector panel button"
        ALWAYS get the correct selector, regardless of what the LLM generated or what was in the DOM.
        
        This is a safety net for cases where:
        1. The DOM scraper missed the correct element
        2. The LLM picked a similar-looking but incorrect selector
        3. The element wasn't visible at scrape time but has a known data-test-id
        
        Args:
            steps: List of test steps with selectors
            
        Returns:
            Steps with corrected selectors where applicable
        """
        fixed_count = 0
        
        for step in steps:
            description = step.get("description", "")
            selector = step.get("selector")
            action = step.get("action", "")
            
            # Only apply to click/type actions that have selectors
            if not selector or action in ["gojs_click", "gojs_drag", "goto", "wait"]:
                continue
            
            # Apply the override
            corrected_selector = apply_natural_language_selector_override(
                description, selector, step.get("value")
            )
            
            if corrected_selector != selector:
                step["selector"] = corrected_selector
                fixed_count += 1
        
        if fixed_count > 0:
            logger.info(f"Applied {fixed_count} natural language selector override(s)")
        
        return steps

    @staticmethod
    def _mentions_shortcut(text: Optional[str], shortcuts: tuple[str, ...]) -> bool:
        """Return True when text contains any keyboard shortcut spelling."""
        if not text:
            return False

        text_lower = text.lower()
        return any(shortcut in text_lower for shortcut in shortcuts)

    @staticmethod
    def _step_targets_toolbar_button(step: Dict[str, Any], button_name: str, selector_token: str) -> bool:
        """Detect LLM output that clicked a toolbar button instead of using a shortcut."""
        if str(step.get("action", "")).lower() != "click":
            return False

        selector = (step.get("selector") or "").lower()
        description = (step.get("description") or "").lower()
        return selector_token in selector or f"{button_name} button" in description

    @staticmethod
    def _mentions_copy_intent(text: Optional[str]) -> bool:
        """Detect natural-language copy intent without requiring keyboard jargon."""
        if not text:
            return False
        text_lower = text.lower()
        return bool(
            re.search(r"\b(copy|copied|duplicate|duplicated|clone|cloned)\b", text_lower)
            and not re.search(r"\bcopy\s+button\b", text_lower)
        )

    @staticmethod
    def _mentions_paste_intent(text: Optional[str]) -> bool:
        """Detect natural-language paste intent without requiring keyboard jargon."""
        if not text:
            return False
        text_lower = text.lower()
        return bool(
            re.search(r"\b(paste|pasted|insert\s+copied|drop\s+copied)\b", text_lower)
            and not re.search(r"\bpaste\s+button\b", text_lower)
        )

    @staticmethod
    def _requests_toolbar_button(text: Optional[str], button_name: str) -> bool:
        """True when prompt explicitly asks to click a toolbar copy/paste button."""
        if not text:
            return False
        text_lower = text.lower()
        return bool(
            re.search(rf"\b(click|tap|press)\s+(?:the\s+)?{button_name}\s+button\b", text_lower)
            or re.search(rf"\b{button_name}\s+button\s+in\s+(?:the\s+)?toolbar\b", text_lower)
        )

    def _normalize_keyboard_shortcut_steps(
        self,
        steps: List[Dict[str, Any]],
        user_prompt: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Rewrite mistaken toolbar click steps into keyboard shortcut actions.

        The execution layer already supports `press_key_combination`, but some LLM
        generations still map Ctrl+C/Ctrl+V to copy/paste toolbar buttons. This
        post-processing keeps the generated suite aligned with the user's intent.
        """
        if not steps:
            return steps

        copy_shortcuts = (
            "ctrl+c",
            "ctrl + c",
            "ctrl c",
            "control+c",
            "control + c",
            "control c",
        )
        paste_shortcuts = (
            "ctrl+v",
            "ctrl + v",
            "ctrl v",
            "control+v",
            "control + v",
            "control v",
        )

        prompt_requests_copy_shortcut = self._mentions_shortcut(user_prompt, copy_shortcuts)
        prompt_requests_paste_shortcut = self._mentions_shortcut(user_prompt, paste_shortcuts)
        prompt_requests_copy_intent = self._mentions_copy_intent(user_prompt)
        prompt_requests_paste_intent = self._mentions_paste_intent(user_prompt)
        prompt_requests_copy_button = self._requests_toolbar_button(user_prompt, "copy")
        prompt_requests_paste_button = self._requests_toolbar_button(user_prompt, "paste")

        normalized_steps: List[Dict[str, Any]] = []
        rewrite_count = 0

        for step in steps:
            description = step.get("description") or ""
            step_mentions_copy_shortcut = self._mentions_shortcut(description, copy_shortcuts)
            step_mentions_paste_shortcut = self._mentions_shortcut(description, paste_shortcuts)
            step_mentions_copy_intent = self._mentions_copy_intent(description)
            step_mentions_paste_intent = self._mentions_paste_intent(description)
            clicks_copy_toolbar = self._step_targets_toolbar_button(step, "copy", "copy-btn")
            clicks_paste_toolbar = self._step_targets_toolbar_button(step, "paste", "paste-btn")

            shortcut_keys: Optional[str] = None
            shortcut_description: Optional[str] = None

            rewrite_copy = (
                clicks_copy_toolbar
                and not prompt_requests_copy_button
                and (
                    step_mentions_copy_shortcut
                    or step_mentions_copy_intent
                    or prompt_requests_copy_shortcut
                    or prompt_requests_copy_intent
                )
            )
            rewrite_paste = (
                clicks_paste_toolbar
                and not prompt_requests_paste_button
                and (
                    step_mentions_paste_shortcut
                    or step_mentions_paste_intent
                    or prompt_requests_paste_shortcut
                    or prompt_requests_paste_intent
                )
            )

            if rewrite_copy:
                shortcut_keys = "Control+C"
                shortcut_description = (
                    "Press Ctrl+C to copy the current selection"
                    if (step_mentions_copy_shortcut or prompt_requests_copy_shortcut)
                    else "Copy the current selection"
                )
            elif rewrite_paste:
                shortcut_keys = "Control+V"
                shortcut_description = (
                    "Press Ctrl+V to paste the current selection"
                    if (step_mentions_paste_shortcut or prompt_requests_paste_shortcut)
                    else "Paste the current selection"
                )

            if shortcut_keys:
                rewritten_step = step.copy()
                rewritten_step["action"] = "press_key_combination"
                rewritten_step["keys"] = shortcut_keys
                rewritten_step["value"] = shortcut_keys
                rewritten_step["description"] = shortcut_description
                for field in ("selector", "url", "timeout", "tab_index"):
                    rewritten_step.pop(field, None)
                normalized_steps.append(rewritten_step)
                rewrite_count += 1
                continue

            normalized_steps.append(step)

        if rewrite_count > 0:
            logger.info(f"Rewrote {rewrite_count} keyboard shortcut step(s) from toolbar clicks")

        return normalized_steps

    @staticmethod
    def _extract_gojs_node_identifier_from_description(description: Optional[str]) -> Optional[str]:
        """Best-effort extraction of a GoJS node name from step description text."""
        if not description:
            return None

        quoted_target_patterns = [
            r"[Cc]lick\s+(?:on\s+)?(?:the\s+)?['\"]([^'\"]+)['\"]",
            r"[Ss]elect\s+(?:the\s+)?['\"]([^'\"]+)['\"]",
            r"[Cc]hoose\s+(?:the\s+)?['\"]([^'\"]+)['\"]",
            r"[Cc]trl[-\s]*click\s+(?:on\s+)?(?:the\s+)?['\"]([^'\"]+)['\"]",
        ]
        for pattern in quoted_target_patterns:
            quoted_match = re.search(pattern, description)
            if quoted_match:
                return quoted_match.group(1).strip()

        patterns = [
            r"[Cc]lick\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+node|\s+element|\s+button)?$",
            r"[Ss]elect\s+(?:the\s+)?(.+?)(?:\s+node|\s+element|\s+checkbox)?$",
            r"[Cc]hoose\s+(?:the\s+)?(.+?)(?:\s+node|\s+element)?$",
            r"[Cc]trl[-\s]*click\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+node|\s+element)?$",
        ]
        location_splits = [' inside ', ' inside the ', ' within ', ' in ', ' from ', ' on ', ' into ']

        for pattern in patterns:
            match = re.search(pattern, description.strip())
            if not match:
                continue

            extracted = match.group(1).strip()
            for split in location_splits:
                lower = extracted.lower()
                if split in lower:
                    extracted = extracted[:lower.find(split)].strip()
                    break

            for suffix in [" checkbox", " node", " element", " from", " in", " on"]:
                if extracted.lower().endswith(suffix):
                    extracted = extracted[:-len(suffix)].strip()

            if extracted:
                return extracted

        return None

    @staticmethod
    def _extract_expanded_group_context(description: Optional[str]) -> Optional[str]:
        """Extract shared expanded-group context from step descriptions."""
        if not description:
            return None

        patterns = [
            r"(inside\s+(?:the\s+)?expanded\s+['\"][^'\"]+['\"])",
            r"(within\s+(?:the\s+)?expanded\s+['\"][^'\"]+['\"])",
            r"(in\s+(?:the\s+)?expanded\s+['\"][^'\"]+['\"])",
            r"(inside\s+(?:the\s+)?expanded\s+[A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,5})",
            r"(within\s+(?:the\s+)?expanded\s+[A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,5})",
            r"(in\s+(?:the\s+)?expanded\s+[A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,5})",
        ]

        for pattern in patterns:
            match = re.search(pattern, description, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return None

    @staticmethod
    def _is_gojs_selection_step(step: Dict[str, Any]) -> bool:
        """Detect selection-like steps that should target GoJS nodes."""
        action = str(step.get("action", "")).lower()
        description = str(step.get("description", "")).lower()
        if action == "gojs_click":
            return True
        if action not in {"click", "select"}:
            return False
        return description.startswith(("select ", "click ", "choose ", "ctrl-click ", "ctrl click "))

    def _normalize_gojs_selection_steps(
        self,
        steps: List[Dict[str, Any]],
        user_prompt: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Delegate to shared GoJS step normalizer (batch parse and tests)."""
        from ..utils.gojs_step_normalizer import normalize_gojs_selection_steps

        return normalize_gojs_selection_steps(steps, user_prompt)
    
    @staticmethod
    def _coerce_generation_json_shape(parsed: Any) -> Any:
        """
        Align LLM JSON with what _parse_llm_response expects.

        Some models mirror the per-step RESPONSE FORMAT example (one object with
        \"action\") for full runs, which would otherwise parse as empty (no top-level
        \"steps\" or \"test_cases\"). Also normalizes common camelCase keys.
        """
        if isinstance(parsed, list):
            steps = [x for x in parsed if isinstance(x, dict) and isinstance(x.get("action"), str)]
            if steps:
                logger.info(
                    "Coerced LLM JSON: root list of step objects -> {\"steps\": [...]} (%d steps)",
                    len(steps),
                )
                return {"steps": steps}
            return parsed

        if not isinstance(parsed, dict):
            return parsed

        out = dict(parsed)
        if "test_cases" not in out and "testCases" in out:
            out["test_cases"] = out.pop("testCases")
        if "steps" not in out and "Steps" in out:
            out["steps"] = out.pop("Steps")

        if "test_cases" in out and isinstance(out["test_cases"], list):
            fixed_cases = []
            for tc in out["test_cases"]:
                if isinstance(tc, dict) and "steps" not in tc and "Steps" in tc:
                    tc = dict(tc)
                    tc["steps"] = tc.pop("Steps")
                fixed_cases.append(tc)
            out["test_cases"] = fixed_cases

        if "test_cases" in out or "steps" in out:
            return out

        if isinstance(out.get("action"), str):
            logger.info(
                'Coerced LLM JSON: single step object -> {"steps": [object]} (action=%s)',
                out.get("action"),
            )
            return {"steps": [out]}

        return out
    
    def _parse_llm_response(
        self,
        raw_response: str,
        provider_name: str,
        model_name: str,
        tokens_used: int = 0,
        user_prompt: str = None,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Parse LLM response into structured format.
        
        Args:
            raw_response: Raw text from LLM
            provider_name: Name of the provider
            model_name: Model used
            tokens_used: Number of tokens consumed
            
        Returns:
            LLMResponse with parsed steps
        """
        try:
            # Extract JSON from response (handles markdown blocks)
            json_str = self.prompts.extract_json_from_response(raw_response)
            
            # Parse JSON
            parsed = json.loads(json_str)
            parsed = self._coerce_generation_json_shape(parsed)
            if not isinstance(parsed, dict):
                logger.warning(
                    "%s: expected JSON object after shape coercion, got %s",
                    provider_name,
                    type(parsed).__name__,
                )
                return LLMResponse(
                    steps=[],
                    raw_response=raw_response,
                    provider=provider_name,
                    model=model_name,
                    tokens_used=tokens_used,
                )
            
            # Handle new format with multiple test cases
            if "test_cases" in parsed:
                all_steps = []
                test_cases = parsed.get("test_cases", [])
                
                # Detect if this is prescriptive mode and should be merged
                is_prescriptive = False
                if user_prompt:
                    detected_mode = self.prompts._detect_generation_mode(user_prompt)
                    is_prescriptive = (detected_mode == "prescriptive")
                    if is_prescriptive and len(test_cases) > 1:
                        logger.warning(f"Prescriptive mode detected but LLM generated {len(test_cases)} test cases - will merge into ONE")
                
                # If prescriptive mode and multiple test cases, merge them into one
                if is_prescriptive and len(test_cases) > 1:
                    # Merge all test cases into one comprehensive test case
                    merged_steps = []
                    for test_case in test_cases:
                        case_steps = test_case.get("steps", [])
                        merged_steps.extend(case_steps)
                    
                    # DON'T reorder in prescriptive mode - preserve user's exact step order
                    logger.info(f"Prescriptive mode: Preserving user's exact step order (no reordering)")
                    
                    # Generate a comprehensive name based on all steps
                    merged_name = self._generate_test_case_name_from_steps(merged_steps, 0)
                    
                    logger.info(f"Merged {len(test_cases)} test cases into ONE: '{merged_name}' with {len(merged_steps)} steps")
                    
                    # Add test case metadata to each step
                    for step in merged_steps:
                        step["test_case_group"] = merged_name
                        step["test_case_type"] = "positive"  # Default to positive for prescriptive
                        step["test_case_description"] = f"Comprehensive test covering all specified actions"
                        all_steps.append(step)
                else:
                    # Process test cases normally (exploratory mode or single test case)
                    
                    # FIX: In exploratory mode, only use FIRST test case to avoid duplicates
                    # When LLM generates 10 test cases, each has "click login" → 10 duplicate clicks!
                    # Solution: Only execute the first (positive) test case
                    if len(test_cases) > 1:
                        logger.info(f"Exploratory mode: {len(test_cases)} test cases generated")
                        logger.info(f"   Available test cases:")
                        for idx, tc in enumerate(test_cases):
                            tc_name = tc.get("name", "Unnamed")
                            tc_type = tc.get("type", "unknown")
                            logger.info(f"      {idx+1}. [{tc_type}] {tc_name}")
                        
                        # Use only the FIRST test case (usually positive scenario)
                        logger.info(f"   Using FIRST test case to avoid duplicate steps")
                        logger.info(f"   Tip: To test multiple scenarios, run test generation multiple times")
                        test_cases = [test_cases[0]]  # Keep only first test case
                    
                    for group_idx, test_case in enumerate(test_cases):
                        case_name = test_case.get("name", "Unnamed Test Case")
                        case_type = test_case.get("type", "unknown")
                        case_description = test_case.get("description", "")
                        case_steps = test_case.get("steps", [])
                        
                        # Validate and fix generic test case names
                        if self._is_generic_test_name(case_name):
                            logger.warning(f"Generic test name detected: '{case_name}' - generating better name")
                            case_name = self._generate_test_case_name_from_steps(case_steps, group_idx)
                            logger.info(f"Improved test name: '{case_name}'")
                        
                        # Reorder steps for logical flow - SKIP in prescriptive mode to preserve user's exact order
                        if is_prescriptive:
                            logger.info(f"Prescriptive mode: Preserving user's exact step order (no reordering)")
                        else:
                            case_steps = self._reorder_steps_logically(case_steps)
                        
                        # Add test case metadata to each step
                        for step in case_steps:
                            step["test_case_group"] = case_name
                            step["test_case_type"] = case_type
                            step["test_case_description"] = case_description
                            all_steps.append(step)
                
                if not all_steps:
                    logger.warning(f"{provider_name} returned no steps in test cases")
                    return LLMResponse(
                        steps=[],
                        raw_response=raw_response,
                        provider=provider_name,
                        model=model_name,
                        tokens_used=tokens_used
                    )
                
                logger.info(f"{provider_name} generated {len(test_cases)} test cases with {len(all_steps)} total steps")
                
                all_steps = self._normalize_gojs_selection_steps(all_steps, user_prompt)
                all_steps = self._normalize_keyboard_shortcut_steps(all_steps, user_prompt)

                # CRITICAL VALIDATION: Check if LLM hallucinated selectors
                # This catches when LLM invents selectors not in the scraped DOM
                if page_elements and page_elements.get("elements"):
                    hallucinated_selectors = self._validate_selectors_against_dom(all_steps, page_elements)
                    if hallucinated_selectors:
                        logger.error(f"LLM HALLUCINATED {len(hallucinated_selectors)} SELECTORS!")
                        logger.error(f"   Invented selectors: {hallucinated_selectors[:5]}")  # Show first 5
                        logger.error(f"   These selectors were NOT in the scraped page elements!")
                        logger.error(f"   This usually means:")
                        logger.error(f"      1. The login form is HIDDEN - add a 'Click Sign In' step FIRST")
                        logger.error(f"      2. Wrong URL - navigate to the actual login page")
                        logger.error(f"      3. Form loads dynamically - add a wait step after navigation")
                        
                        # Auto-fix wrong element types (e.g., a >> text="Insurance" → button >> text="Insurance")
                        all_steps = self._auto_fix_wrong_element_types(all_steps, page_elements)
                
                # Apply natural language selector overrides (ensures correct selectors for known patterns)
                all_steps = self._apply_natural_language_overrides(all_steps)
                
                return LLMResponse(
                    steps=all_steps,
                    raw_response=raw_response,
                    provider=provider_name,
                    model=model_name,
                    tokens_used=tokens_used
                )
            
            # Handle legacy format with direct steps array (for backward compatibility)
            else:
                steps = parsed.get("steps", [])
                
                if not steps:
                    logger.warning(f"{provider_name} returned no steps")
                    return LLMResponse(
                        steps=[],
                        raw_response=raw_response,
                        provider=provider_name,
                        model=model_name,
                        tokens_used=tokens_used
                    )
                
                logger.warning(f"{provider_name} returned legacy format - converting to test cases")
                steps = self._normalize_gojs_selection_steps(steps, user_prompt)
                steps = self._normalize_keyboard_shortcut_steps(steps, user_prompt)
                
                # Detect if this is prescriptive mode - if so, DON'T split into multiple test cases
                is_prescriptive = False
                if user_prompt:
                    detected_mode = self.prompts._detect_generation_mode(user_prompt)
                    is_prescriptive = (detected_mode == "prescriptive")
                    if is_prescriptive:
                        logger.info(f"Prescriptive mode detected - will create ONE test case with all {len(steps)} steps")
                
                # If prescriptive mode, treat all steps as ONE test case
                if is_prescriptive:
                    logger.info(f"Prescriptive mode: Preserving user's exact step order (no reordering)")
                    reordered_steps = steps  # Keep original order
                    
                    # Generate comprehensive name based on all steps
                    case_name = self._generate_test_case_name_from_steps(reordered_steps, 0)
                    
                    logger.info(f"Created ONE test case: '{case_name}' with {len(reordered_steps)} steps")
                    
                    # Add test case metadata to each step
                    converted_steps = []
                    for step in reordered_steps:
                        step["test_case_group"] = case_name
                        step["test_case_type"] = "positive"
                        step["test_case_description"] = f"Comprehensive test following user instructions"
                        converted_steps.append(step)
                    
                    return LLMResponse(
                        steps=converted_steps,
                        raw_response=raw_response,
                        provider=provider_name,
                        model=model_name,
                        tokens_used=tokens_used
                    )
                
                # Exploratory mode: Group steps into logical test cases (every 6-10 steps = 1 test case)
                converted_steps = []
                step_groups = []
                current_group = []
                
                for i, step in enumerate(steps):
                    current_group.append(step)
                    # Create groups of 6-10 steps, or at logical breakpoints
                    if (len(current_group) >= 8 or 
                        i == len(steps) - 1 or
                        (step.get("action") == "assert_url" and len(current_group) >= 4)):
                        step_groups.append(current_group)
                        current_group = []
                
                # Convert each group to a test case
                test_case_types = ["positive", "negative", "boundary", "negative"]
                
                for group_idx, group_steps in enumerate(step_groups):
                    case_type = test_case_types[min(group_idx, len(test_case_types) - 1)]
                    
                    # Generate intelligent name based on step actions
                    case_name = self._generate_test_case_name_from_steps(group_steps, group_idx)
                    
                    # Reorder steps for logical flow
                    group_steps = self._reorder_steps_logically(group_steps)
                    
                    # Add test case metadata to each step
                    for step in group_steps:
                        step["test_case_group"] = case_name  # Use clean name without (Group X) suffix
                        step["test_case_type"] = case_type
                        step["test_case_description"] = f"Auto-converted from legacy format - {case_name.lower()}"
                        converted_steps.append(step)
                
                logger.info(f"{provider_name} converted {len(step_groups)} groups with {len(converted_steps)} total steps")
                
                return LLMResponse(
                    steps=converted_steps,
                    raw_response=raw_response,
                    provider=provider_name,
                    model=model_name,
                    tokens_used=tokens_used
                )
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON from {provider_name}: {e}")
            logger.error(f"JSON extraction attempt: {json_str[:500]}...")
            logger.error(f"Raw response (first 1000 chars): {raw_response[:1000]}...")
            
            # Try to provide a more helpful error message
            if "test_cases" in raw_response:
                logger.info("Response contains 'test_cases' - likely comprehensive format")
            if "steps" in raw_response:
                logger.info("Response contains 'steps' - has step data")
            
            # Return empty response
            return LLMResponse(
                steps=[],
                raw_response=raw_response,
                provider=provider_name,
                model=model_name,
                tokens_used=tokens_used
            )
        except Exception as e:
            logger.error(f"Unexpected error parsing {provider_name} response: {e}")
            
            return LLMResponse(
                steps=[],
                raw_response=raw_response,
                provider=provider_name,
                model=model_name,
                tokens_used=tokens_used
            )
    
    def _is_generic_test_name(self, name: str) -> bool:
        """
        Check if a test case name is generic/unprofessional and needs to be replaced.
        
        Args:
            name: Test case name to validate
            
        Returns:
            True if name is generic and should be replaced
        """
        if not name or not name.strip():
            return True
        
        name_lower = name.lower().strip()
        
        # Generic patterns that should be rejected
        generic_patterns = [
            "test case",
            "test scenario",
            "test group",
            "scenario",
            "case",
            "unnamed",
            "untitled",
            "default",
            "test 1",
            "test 2",
            "test 3",
        ]
        
        # Check if name matches generic patterns
        for pattern in generic_patterns:
            if pattern in name_lower:
                # Check if it's truly generic (e.g., "Test Case 2" not "Login Test Case")
                if name_lower.startswith(pattern) or name_lower.endswith(pattern):
                    return True
                # Also reject if it's ONLY a pattern + number
                if name_lower.replace(pattern, "").strip().isdigit():
                    return True
        
        # Reject if name is too short (less than 3 words minimum for descriptive name)
        if len(name.split()) < 2:
            return True
        
        return False
    
    def _generate_test_case_name_from_steps(self, steps: List[Dict[str, Any]], group_idx: int) -> str:
        """
        Generate an intelligent test case name based on the END GOAL/OUTCOME.
        
        Strategy: Focus on what the user is trying to ACCOMPLISH (outcome),
        not the individual steps (journey).
        
        NEVER returns generic names like "Test Case X" - always generates descriptive names.
        
        Args:
            steps: List of test steps
            group_idx: Index of this test case group
            
        Returns:
            Concise, outcome-focused test case name (2-4 words ideal)
        """
        if not steps:
            return "Unnamed Test Scenario"
        
        # Analyze all steps to determine the PRIMARY BUSINESS GOAL
        has_login = False
        has_logout = False
        has_register = False
        has_add_to_cart = False
        has_remove_from_cart = False
        has_checkout = False
        has_search = False
        has_profile_update = False
        has_verification = False
        has_form_fill = False
        has_error_check = False
        is_empty_field = False
        is_invalid_data = False
        
        # Track specific actions for better naming
        action_types = []
        key_selectors = []
        
        for step in steps:
            description = step.get("description", "").lower()
            action = step.get("action", "")
            selector = step.get("selector", "").lower()
            value = step.get("value", "").lower() if step.get("value") else ""
            
            # Track action types
            action_types.append(action)
            if selector:
                key_selectors.append(selector)
            
            # Detect key business actions
            if "login" in description or "log in" in description or "sign in" in description:
                has_login = True
            if "logout" in description or "log out" in description or "sign out" in description:
                has_logout = True
            if "register" in description or "signup" in description or "sign up" in description:
                has_register = True
            if ("add" in description and "cart" in description) or "add to cart" in description:
                has_add_to_cart = True
            if ("remove" in description and "cart" in description) or "remove from cart" in description:
                has_remove_from_cart = True
            if "checkout" in description or "purchase" in description or "order" in description or "payment" in description:
                has_checkout = True
            if "search" in description or "find" in description:
                has_search = True
            if "profile" in description and ("edit" in description or "update" in description or "save" in description):
                has_profile_update = True
            if action in ["assert", "assert_url", "assert_text", "wait_for_text"] and ("success" in description or "verify" in description or "error" in description):
                has_verification = True
            if action == "type" and any(keyword in selector or keyword in description for keyword in ["firstname", "lastname", "name", "email", "address", "phone", "city", "zip", "postal"]):
                has_form_fill = True
            if "error" in description or "invalid" in description or "failed" in description or "required" in description:
                has_error_check = True
            if "empty" in description or ("" == value and action == "type"):
                is_empty_field = True
            if any(keyword in description for keyword in ["invalid", "wrong", "incorrect", "bad"]):
                is_invalid_data = True
        
        # Determine PRIMARY OUTCOME based on end goal
        # Priority: Checkout > Register > Profile Update > Add to Cart > Search > Login > Verify
        
        # Positive scenario names
        if has_checkout or (has_add_to_cart and has_verification and not has_error_check):
            return "Complete Purchase"
        
        elif has_register and has_verification and not has_error_check:
            return "Complete Registration"
        
        elif has_profile_update and not has_error_check:
            return "Update User Profile"
        
        elif has_add_to_cart and not has_remove_from_cart and not has_error_check:
            if has_search:
                return "Search and Add to Cart"
            else:
                return "Add Product to Cart"
        
        elif has_remove_from_cart:
            return "Remove Item from Cart"
        
        elif has_search and has_verification and not has_error_check:
            return "Search Products"
        
        elif has_login and has_verification and not has_error_check:
            return "Successful Login"
        
        elif has_logout:
            return "User Logout"
        
        # Negative/error scenario names
        elif has_error_check or is_empty_field or is_invalid_data:
            if has_login:
                if is_empty_field:
                    return "Empty Login Fields Validation"
                elif is_invalid_data:
                    return "Invalid Login Credentials"
                else:
                    return "Login Error Handling"
            elif has_register:
                if is_empty_field:
                    return "Empty Registration Fields"
                elif is_invalid_data:
                    return "Invalid Registration Data"
                else:
                    return "Registration Validation"
            elif has_checkout:
                if is_empty_field:
                    return "Empty Checkout Fields"
                else:
                    return "Checkout Validation"
            elif has_form_fill:
                return "Form Validation Error"
            else:
                return "Input Validation Test"
        
        # Try to extract meaningful outcome from final assertions
        for step in reversed(steps):  # Check from end backwards
            description = step.get("description", "").lower()
            action = step.get("action", "")
            
            if action in ["assert", "assert_url", "assert_text", "wait_for_text"]:
                if "dashboard" in description or "inventory" in description:
                    return "Access Dashboard"
                elif "profile" in description:
                    return "View User Profile"
                elif "cart" in description:
                    return "View Shopping Cart"
                elif "product" in description or "item" in description:
                    return "View Product Details"
                elif "confirmation" in description or "thank you" in description:
                    return "Order Confirmation"
                elif "error" in description:
                    return "Error Message Validation"
        
        # Try to infer from dominant action types (avoid "Test" suffix in names)
        if action_types.count("type") > 3 and action_types.count("click") > 0:
            return "Form Submission Flow"
        elif action_types.count("click") > 3:
            return "Navigation Workflow"
        elif action_types.count("assert") > 2 or action_types.count("assert_text") > 2:
            return "Data Verification"
        
        # Last resort: Generate descriptive name from first and last actions
        if len(steps) >= 2:
            first_desc = steps[0].get("description", "")
            last_desc = steps[-1].get("description", "")
            
            # Extract key action words
            first_action_word = ""
            last_action_word = ""
            
            for word in ["login", "register", "search", "add", "checkout", "verify", "navigate"]:
                if word in first_desc.lower():
                    first_action_word = word.title()
                    break
            
            for word in ["purchase", "cart", "verify", "confirmation", "dashboard", "profile"]:
                if word in last_desc.lower():
                    last_action_word = word.title()
                    break
            
            if first_action_word and last_action_word and first_action_word != last_action_word:
                return f"{first_action_word} to {last_action_word}"
            elif last_action_word:
                return f"{last_action_word} Workflow"
            elif first_action_word:
                return f"{first_action_word} Flow"
        
        # Absolute fallback - but still descriptive (avoid "Test" in name)
        if has_login:
            return "User Authentication Flow"
        elif has_form_fill:
            return "Form Interaction Flow"
        else:
            return f"Workflow Scenario {group_idx + 1}"
    
    def _reorder_steps_logically(self, steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Reorder test steps to follow a logical flow within a test case.
        
        Uses flow-aware logic that understands e-commerce patterns:
        1. Navigation → Login form → Login button → Shopping → Checkout button → Checkout form → Submit → Verify
        
        Args:
            steps: List of test step dictionaries
            
        Returns:
            Reordered list of steps in logical sequence
        """
        if len(steps) <= 2:
            return steps  # No point reordering 1-2 steps
        
        logger.info(f"Analyzing {len(steps)} steps for logical reordering...")
        
        # Categorize steps by their semantic meaning, not just action type
        navigation = []
        form_reveal_buttons = []  # buttons that reveal forms (e.g., "Sign in/Register" link)
        login_fields = []  # username, password
        login_submit_button = []  # actual submit/login buttons
        shopping_actions = []  # add to cart, view cart
        checkout_button = []
        checkout_form_fields = []  # firstname, lastname, address, etc.
        submit_buttons = []  # continue, finish, submit
        verifications = []
        other_steps = []
        
        # Keywords for classification
        login_field_keywords = ["username", "user-name", "user_name", "password", "passwd", "pwd", "email", "e-mail", "login"]
        checkout_field_keywords = ["firstname", "first-name", "first_name", "lastname", "last-name", "last_name", "postal", "zip", "zipcode", "address", "city", "phone", "country", "card", "payment"]
        shopping_keywords = ["cart", "add", "product", "item", "inventory"]
        
        # First pass: check if we have login fields in the test case
        has_login_fields = False
        for step in steps:
            action = step.get("action", "")
            description = step.get("description", "").lower()
            selector = step.get("selector", "").lower() if step.get("selector") else ""
            if action == "type" and any(keyword in description or keyword in selector for keyword in login_field_keywords):
                has_login_fields = True
                break
        
        # Second pass: classify all steps
        for step in steps:
            action = step.get("action", "")
            description = step.get("description", "").lower()
            selector = step.get("selector", "").lower() if step.get("selector") else ""
            
            # Navigation always first
            if action == "goto":
                navigation.append(step)
            
            # Verifications always last
            elif action in ["assert", "assert_url", "assert_text", "assert_attribute", "wait_for_text", "wait_for_url"]:
                verifications.append(step)
            
            # Detect login form fields (username, password)
            elif action == "type" and any(keyword in description or keyword in selector for keyword in login_field_keywords):
                login_fields.append(step)
            
            # Detect login-related button clicks - distinguish between form reveal vs submit
            elif action == "click" and has_login_fields and any(keyword in description or keyword in selector for keyword in 
                ["login", "signin", "sign in", "sign-in", "log in", "log-in", "submit", "enter", "register"]):
                # If description contains "register" or "sign in/register", it's a form reveal button
                if any(phrase in description for phrase in ["register", "sign in/register", "signin/register", "login/register"]):
                    form_reveal_buttons.append(step)
                # If it's just "sign in" or "login" without "register", it's likely a submit button
                else:
                    login_submit_button.append(step)
            
            # Detect checkout button (must come BEFORE checkout form fields)
            elif action == "click" and ("checkout" in description or "checkout" in selector):
                checkout_button.append(step)
            
            # Detect checkout form fields (firstname, lastname, address, etc.)
            elif action == "type" and any(keyword in description or keyword in selector for keyword in checkout_field_keywords):
                checkout_form_fields.append(step)
            
            # Detect submit/continue/finish buttons (must come AFTER form fields)
            elif action == "click" and any(keyword in description for keyword in ["continue", "finish", "submit", "complete", "place order"]):
                submit_buttons.append(step)
            
            # Detect shopping actions (add to cart, view cart)
            elif any(keyword in description for keyword in shopping_keywords):
                shopping_actions.append(step)
            
            # Everything else
            else:
                other_steps.append(step)
        
        # Build the reordered sequence following logical flow
        reordered = []
        
        # 1. Navigation first
        reordered.extend(navigation)
        logger.info(f"  Added {len(navigation)} navigation steps")
        
        # 2. Form reveal buttons (e.g., "Sign in/Register" link that opens the form)
        reordered.extend(form_reveal_buttons)
        if form_reveal_buttons:
            logger.info(f"  Added {len(form_reveal_buttons)} form reveal buttons (before fields)")
        
        # 3. Login form fields (username, password) - AFTER reveal button
        reordered.extend(login_fields)
        if login_fields:
            logger.info(f"  Added {len(login_fields)} login form fields")
        
        # 4. Login submit button (after login fields)
        reordered.extend(login_submit_button)
        if login_submit_button:
            logger.info(f"  Added {len(login_submit_button)} login submit button clicks")
        
        # 5. Shopping actions (add to cart, view cart, etc.)
        reordered.extend(shopping_actions)
        if shopping_actions:
            logger.info(f"  Added {len(shopping_actions)} shopping actions")
        
        # 6. Checkout button (MUST come before checkout form)
        reordered.extend(checkout_button)
        if checkout_button:
            logger.info(f"  Added {len(checkout_button)} checkout button clicks")
        
        # 7. Checkout form fields (AFTER checkout button)
        reordered.extend(checkout_form_fields)
        if checkout_form_fields:
            logger.info(f"  Added {len(checkout_form_fields)} checkout form fields (after checkout button)")
        
        # 8. Submit/Continue/Finish buttons (AFTER form fields)
        reordered.extend(submit_buttons)
        if submit_buttons:
            logger.info(f"  Added {len(submit_buttons)} submit/continue buttons")
        
        # 9. Other steps
        reordered.extend(other_steps)
        if other_steps:
            logger.info(f"  Added {len(other_steps)} other steps")
        
        # 10. Verifications last
        reordered.extend(verifications)
        if verifications:
            logger.info(f"  Added {len(verifications)} verification steps")
        
        logger.info(f"Reordering complete: {len(steps)} steps reorganized into logical flow")
        
        # Log the reordered sequence for debugging
        logger.info(f"Reordered sequence:")
        for i, step in enumerate(reordered, 1):
            logger.info(f"    {i}. [{step.get('action')}] {step.get('description', 'No description')}")
        
        return reordered
    
    @abstractmethod
    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Generate test steps (must be implemented by subclass).

        Args:
            prompt: Natural language test description
            target_url: URL being tested
            page_elements: DOM elements from page

        Returns:
            LLMResponse with generated steps
        """
        pass

    async def generate_single_step(
        self,
        remaining_instructions: str,
        completed_steps: List[Dict[str, Any]],
        page_elements: Dict[str, Any],
        current_url: str = "",
        current_instruction_index: int = None,
        instruction_list: List[str] = None
    ) -> Dict[str, Any]:
        """
        Generate a SINGLE next step using progressive generation.
        
        This method is used for step-by-step test generation where we
        re-scrape the DOM after each step. This solves the multi-step
        login problem where elements only appear after page transitions.
        
        NEW: Index-based tracking for reliable execution of repeated instructions.
        
        Args:
            remaining_instructions: Instructions not yet completed (legacy)
            completed_steps: Steps already executed
            page_elements: Current DOM elements (freshly scraped)
            current_url: Current page URL
            current_instruction_index: Index of current instruction to execute (0-based)
            instruction_list: Pre-parsed list of all instructions
            
        Returns:
            Single step dict with action, selector, value, description
            Returns {"action": "ERROR", "error": "message"} on API failure
            Returns {"action": "DONE"} when all instructions completed
        """
        try:
            # Check if we're done (index-based check)
            if instruction_list is not None and current_instruction_index is not None:
                if current_instruction_index >= len(instruction_list):
                    logger.info(f"All {len(instruction_list)} instructions completed!")
                    return {"action": "DONE", "description": "All instructions completed"}
            
            # Create progressive prompt (now with index support)
            prompt = self.prompts.create_progressive_step_prompt(
                remaining_instructions=remaining_instructions,
                completed_steps=completed_steps,
                page_elements=page_elements,
                current_url=current_url,
                current_instruction_index=current_instruction_index,
                instruction_list=instruction_list
            )
            
            # Check if prompt returned "DONE" (from index check)
            if prompt == "DONE":
                return {"action": "DONE", "description": "All instructions completed"}
            
            # Log elements for debugging
            elements = page_elements.get("elements", {}) if page_elements else {}
            input_count = len(elements.get("inputs", []))
            button_count = len(elements.get("buttons", []))
            logger.info(f"Progressive step generation - DOM has {input_count} inputs, {button_count} buttons")
            
            # Generate completion
            response_text = await self.generate_completion(prompt)
            
            # Check for API errors in the response
            if response_text and response_text.startswith("Error:"):
                logger.error(f"LLM API error: {response_text}")
                return {"action": "ERROR", "error": response_text, "description": "LLM API call failed"}
            
            # Parse the JSON response
            step = self._parse_single_step_response(response_text)
            
            if step:
                # POST-PROCESSING: Fix click action when instruction mentions "opens new tab"
                # This ensures correct action type even if LLM generates "click" instead of "click_new_tab"
                current_instruction = None
                if instruction_list is not None and current_instruction_index is not None:
                    if current_instruction_index < len(instruction_list):
                        current_instruction = instruction_list[current_instruction_index]
                elif remaining_instructions:
                    # Fallback: use remaining_instructions as current instruction
                    current_instruction = remaining_instructions.split('\n')[0] if '\n' in remaining_instructions else remaining_instructions
                
                step = self._fix_click_for_new_tab(step, current_instruction)
                
                # POST-PROCESSING: Apply natural language selector overrides
                # This ensures correct selectors for known patterns like "inspector panel button"
                if step.get("selector") and step.get("action") in ["click", "type"]:
                    description = step.get("description", "") or current_instruction or ""
                    corrected_selector = apply_natural_language_selector_override(
                        description, step["selector"], step.get("value")
                    )
                    if corrected_selector != step["selector"]:
                        step["selector"] = corrected_selector
                
                # POST-PROCESSING: Validate and correct hallucinated selectors
                # This catches selectors that don't exist in the DOM and corrects them
                if step.get("selector") and step.get("action") in ["click", "type", "clear"]:
                    step = self._validate_and_correct_selector(step, page_elements, current_instruction or "")

                # Progressive generation creates one step at a time; normalize with nearby
                # completed steps and upcoming instructions so [title=...] DOM clicks become gojs_click.
                from ..utils.gojs_step_normalizer import normalize_gojs_selection_steps

                temp_steps = list(completed_steps) + [step]
                if instruction_list is not None and current_instruction_index is not None:
                    for peek_idx in range(
                        current_instruction_index + 1,
                        min(current_instruction_index + 3, len(instruction_list)),
                    ):
                        temp_steps.append({"description": instruction_list[peek_idx]})
                normalized = normalize_gojs_selection_steps(temp_steps)
                step = normalized[len(completed_steps)]
                
                logger.info(f"Generated step: {step.get('action')} - {step.get('selector', step.get('description', ''))[:50]}")
                return step
            else:
                logger.warning(f"Failed to parse step from LLM response")
                return {"action": "ERROR", "error": "Failed to parse LLM response", "description": "Parse error"}
            
        except Exception as e:
            logger.error(f"Single step generation failed: {e}")
            return {"action": "ERROR", "error": str(e), "description": "Exception during step generation"}
    
    def _parse_single_step_response(self, response_text: str) -> Dict[str, Any]:
        """
        Parse LLM response for single step generation.

        Args:
            response_text: Raw LLM response

        Returns:
            Parsed step dict
        """
        try:
            # Clean up the response
            text = response_text.strip()
            
            # Check if LLM returned text explanation instead of JSON
            text_indicators = ["let me", "let's", "to determine", "based on", "analyzing", "the next step is"]
            if any(text.lower().startswith(indicator) for indicator in text_indicators):
                logger.warning(f"LLM returned explanation instead of JSON: {text[:100]}...")
                # Try to find JSON anyway
                pass

            # Try to extract JSON from the response
            # Handle cases where LLM adds extra text
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0].strip()
            elif "```" in text:
                text = text.split("```")[1].split("```")[0].strip()

            # Find the FIRST complete JSON object in text
            # Use a more robust approach to find matching braces
            start_idx = text.find("{")
            if start_idx == -1:
                logger.warning(f"No JSON object found in response: {text[:200]}")
                return None
            
            # Find the matching closing brace
            brace_count = 0
            end_idx = -1
            for i in range(start_idx, len(text)):
                if text[i] == '{':
                    brace_count += 1
                elif text[i] == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        end_idx = i + 1
                        break
            
            if end_idx == -1:
                logger.warning(f"No matching closing brace found: {text[:200]}")
                return None
            
            json_str = text[start_idx:end_idx]
            step = json.loads(json_str)
            
            # Validate required fields
            if "action" not in step:
                logger.warning(f"Step missing 'action' field: {step}")
                return None
            
            return step
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse step JSON: {e}")
            logger.error(f"Response text: {response_text[:500]}")
            return None

    def _fix_click_for_new_tab(self, step: Dict[str, Any], instruction: str) -> Dict[str, Any]:
        """
        POST-PROCESSING FIX: Convert 'click' to 'click_new_tab' when instruction
        mentions that the action opens a new tab.
        
        This fixes a common LLM generation issue where the model generates "click" 
        instead of "click_new_tab" even when the instruction explicitly says the 
        element opens a new tab.
        
        Patterns detected:
        - "opens a new tab"
        - "opens new tab"
        - "in new tab"
        - "which opens a new tab"
        - "that opens new tab"
        
        Args:
            step: The generated step dictionary
            instruction: The original user instruction text
            
        Returns:
            The step with action potentially converted to click_new_tab
        """
        if not step or not instruction:
            return step
        
        # Only process 'click' actions
        if step.get('action') != 'click':
            return step
        
        # Normalize instruction for pattern matching
        instruction_lower = instruction.lower()
        
        # Patterns that indicate the click opens a new tab
        new_tab_patterns = [
            'opens a new tab',
            'opens new tab',
            'in new tab',
            'opens in new tab',
            'opens in a new tab',
            'which opens a new tab',
            'that opens new tab',
            'opens popup',
            'opens a popup',
            'opens in popup',
        ]
        
        # Check if any pattern matches
        should_convert = any(pattern in instruction_lower for pattern in new_tab_patterns)
        
        if should_convert:
            original_action = step.get('action')
            step['action'] = 'click_new_tab'
            logger.info(f"POST-PROCESS FIX: Converted '{original_action}' → 'click_new_tab' (instruction mentions new tab)")
            logger.info(f"   Instruction: {instruction[:80]}...")
        
        return step

    def _validate_and_correct_selector(
        self, 
        step: Dict[str, Any], 
        page_elements: Dict[str, Any],
        instruction: str = ""
    ) -> Dict[str, Any]:
        """
        POST-PROCESSING FIX: Validate selector against page elements and correct if hallucinated.
        
        This function catches the common LLM issue of "hallucinating" selectors that don't
        exist on the page. For example, generating [data-test-id='inspector-name-input']
        when the actual selector is [data-test-id='field-input'].
        
        Known hallucination patterns:
        - 'inspector-name-input' → should be 'field-input'
        - 'name-input' → should be 'field-input'
        - 'inspector-field-input' → should be 'field-input'
        
        Args:
            step: The generated step dictionary
            page_elements: Current DOM elements (scraped from page)
            instruction: The original user instruction (for context)
            
        Returns:
            The step with potentially corrected selector
        """
        if not step or not step.get("selector"):
            return step
        
        selector = step["selector"]
        
        # Known hallucinated selector corrections
        # Maps incorrect patterns to correct selectors
        HALLUCINATION_CORRECTIONS = {
            # Name field hallucinations
            "inspector-name-input": "field-input",
            "name-input": "field-input",
            "inspector-field-input": "field-input",
            "inspector-name": "field-input",
            "name-field": "field-input",
            "input-name": "field-input",
            "inspector-id-input": "field-input",
            "id-input": "field-input",
            "technical-name-input": "field-input",
            # Search field hallucinations
            "search-box": "search-input",
            "search-field": "search-input",
        }
        
        # Extract data-test-id from selector
        import re
        match = re.search(r"\[data-test-id=['\"]([^'\"]+)['\"]\]", selector)
        if match:
            test_id = match.group(1)
            
            # Check if this is a known hallucination
            if test_id in HALLUCINATION_CORRECTIONS:
                corrected_id = HALLUCINATION_CORRECTIONS[test_id]
                corrected_selector = f"[data-test-id='{corrected_id}']"
                
                # Verify the corrected selector exists in page elements (if available)
                should_correct = True
                if page_elements and page_elements.get("elements"):
                    elements = page_elements.get("elements", {})
                    all_selectors = []
                    for element_type in ["inputs", "buttons", "links", "selects"]:
                        for elem in elements.get(element_type, []):
                            all_selectors.append(elem.get("selector", ""))
                    
                    # Check if corrected selector exists
                    if corrected_selector not in all_selectors:
                        # Still correct because we know these are hallucinations
                        logger.warning(f"Corrected selector {corrected_selector} not found in page elements, but applying anyway")
                
                logger.warning(
                    f"HALLUCINATION CORRECTION: '{test_id}' → '{corrected_id}'\n"
                    f"   Original selector: {selector}\n"
                    f"   Corrected selector: {corrected_selector}\n"
                    f"   Instruction: {instruction[:60]}..."
                )
                step["selector"] = corrected_selector
                step["_original_selector"] = selector
                step["_auto_corrected"] = True
        
        return step

    @abstractmethod
    async def generate_completion(self, prompt: str) -> str:
        """
        Generate text completion (must be implemented by subclass).
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated text
        """
        pass
    
    @abstractmethod
    def get_provider_name(self) -> str:
        """
        Get provider name (must be implemented by subclass).
        
        Returns:
            Provider name string
        """
        pass

