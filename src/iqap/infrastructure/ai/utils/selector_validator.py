"""
Selector Validator Utility

This module provides validation and correction for AI-generated selectors.
It prevents selector hallucination by validating generated selectors against
actual page elements and auto-correcting when possible.
"""

import re
import logging
from typing import Dict, Any, List, Optional, Tuple
from difflib import SequenceMatcher

logger = logging.getLogger(__name__)


class SelectorValidator:
    """
    Validates and corrects AI-generated selectors against actual page elements.
    
    This class prevents the common LLM issue of "hallucinating" selectors that
    don't exist on the page by:
    1. Extracting all valid selectors from page elements
    2. Checking if generated selectors exist
    3. Auto-correcting to the closest valid selector when hallucination detected
    """
    
    # Known selector mappings for common UI patterns
    # Maps commonly hallucinated selectors to actual selectors
    KNOWN_SELECTOR_MAPPINGS = {
        # Inspector panel fields - common hallucinations
        "inspector-name-input": "field-input",
        "name-input": "field-input",
        "inspector-field-input": "field-input",
        "name-field": "field-input",
        "input-name": "field-input",
        
        # Description field
        "description-input": "inspector-description-input",
        "desc-input": "inspector-description-input",
        "inspector-desc-input": "inspector-description-input",
        
        # Search input
        "search-input": "search-input",  # Keep as is
        "search-box": "search-input",
        "search-field": "search-input",
    }
    
    # Patterns to detect likely hallucinated selectors
    HALLUCINATION_PATTERNS = [
        r"inspector-name-input",  # Common hallucination for field-input
        r"name-input(?!-)",       # name-input but not name-input-xxx
        r"field-name",            # Inverted pattern
        r"input-field-name",      # Too generic
    ]
    
    def __init__(self, page_elements: Dict[str, Any] = None):
        """
        Initialize the validator with page elements.
        
        Args:
            page_elements: Dictionary containing page elements with selectors
        """
        self.page_elements = page_elements or {}
        self._valid_selectors = set()
        self._selector_details = {}  # Maps selector to element info
        self._extract_selectors()
    
    def _extract_selectors(self) -> None:
        """Extract all valid selectors from page elements."""
        elements = self.page_elements.get("elements", {})
        
        # Process different element types
        for element_type in ["inputs", "buttons", "links", "selects", 
                            "tableRows", "clickableWithTitle", "menuItems"]:
            items = elements.get(element_type, [])
            for item in items:
                selector = item.get("selector", "")
                if selector:
                    self._valid_selectors.add(selector)
                    self._selector_details[selector] = {
                        "type": element_type,
                        "text": item.get("text", ""),
                        "title": item.get("title", ""),
                        "name": item.get("name", ""),
                        "placeholder": item.get("placeholder", ""),
                        "label": item.get("label", ""),
                    }
        
        logger.debug(f"Extracted {len(self._valid_selectors)} valid selectors from page elements")
    
    def extract_data_test_id(self, selector: str) -> Optional[str]:
        """
        Extract data-test-id value from a selector string.
        
        Args:
            selector: CSS selector string
            
        Returns:
            The data-test-id value if found, None otherwise
        """
        # Match [data-test-id='value'] or [data-test-id="value"]
        match = re.search(r'\[data-test-id=[\'"]([^\'"]+)[\'"]\]', selector)
        if match:
            return match.group(1)
        return None
    
    def is_selector_valid(self, selector: str) -> bool:
        """
        Check if a selector exists in the page elements.
        
        Args:
            selector: CSS selector to validate
            
        Returns:
            True if selector is found in page elements
        """
        if not selector:
            return False
        
        # Direct match
        if selector in self._valid_selectors:
            return True
        
        # Check if data-test-id exists in any valid selector
        test_id = self.extract_data_test_id(selector)
        if test_id:
            for valid_selector in self._valid_selectors:
                if test_id in valid_selector:
                    return True
        
        return False
    
    def is_likely_hallucination(self, selector: str) -> bool:
        """
        Check if a selector is likely hallucinated based on known patterns.
        
        Args:
            selector: CSS selector to check
            
        Returns:
            True if selector matches hallucination patterns
        """
        test_id = self.extract_data_test_id(selector)
        if not test_id:
            return False
        
        # Check known hallucination patterns
        for pattern in self.HALLUCINATION_PATTERNS:
            if re.search(pattern, test_id, re.IGNORECASE):
                # But verify it's not actually in the page
                if not self.is_selector_valid(selector):
                    return True
        
        return False
    
    def find_similar_selector(self, selector: str, context: str = "") -> Optional[str]:
        """
        Find the most similar valid selector to a given selector.
        
        Uses string similarity and context clues to find the best match.
        
        Args:
            selector: The potentially invalid selector
            context: Additional context (e.g., step description)
            
        Returns:
            The best matching valid selector, or None if no good match
        """
        test_id = self.extract_data_test_id(selector)
        if not test_id:
            return None
        
        # Check known mappings first
        if test_id in self.KNOWN_SELECTOR_MAPPINGS:
            corrected_id = self.KNOWN_SELECTOR_MAPPINGS[test_id]
            corrected_selector = f"[data-test-id='{corrected_id}']"
            if self.is_selector_valid(corrected_selector):
                logger.info(f"Applied known mapping: {test_id} → {corrected_id}")
                return corrected_selector
        
        # Find by string similarity
        best_match = None
        best_score = 0.0
        
        for valid_selector in self._valid_selectors:
            valid_test_id = self.extract_data_test_id(valid_selector)
            if not valid_test_id:
                continue
            
            # Calculate similarity
            score = SequenceMatcher(None, test_id.lower(), valid_test_id.lower()).ratio()
            
            # Boost score if context keywords match element details
            details = self._selector_details.get(valid_selector, {})
            context_lower = context.lower()
            
            if "name" in context_lower and "field" in valid_test_id.lower():
                score += 0.2
            if "description" in context_lower and "description" in valid_test_id.lower():
                score += 0.3
            if details.get("label", "").lower() in context_lower:
                score += 0.2
            if details.get("placeholder", "").lower() in context_lower:
                score += 0.15
            
            if score > best_score and score > 0.5:  # Minimum threshold
                best_score = score
                best_match = valid_selector
        
        if best_match:
            logger.info(f"Found similar selector: {selector} → {best_match} (score: {best_score:.2f})")
        
        return best_match
    
    def validate_and_correct_step(self, step: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        """
        Validate and potentially correct a test step's selector.
        
        Args:
            step: Test step dictionary with 'selector' key
            
        Returns:
            Tuple of (corrected_step, was_corrected)
        """
        selector = step.get("selector")
        if not selector:
            return step, False
        
        action = step.get("action", "")
        
        # Skip validation for certain actions that don't use DOM selectors
        skip_actions = ["goto", "wait_for_page_load", "gojs_click", "gojs_drag", 
                       "switch_tab", "close_tab", "wait_time", "DONE", "SKIP"]
        if action in skip_actions:
            return step, False
        
        # Check if selector is valid
        if self.is_selector_valid(selector):
            return step, False
        
        # Check for hallucination
        if self.is_likely_hallucination(selector):
            description = step.get("description", "")
            corrected = self.find_similar_selector(selector, description)
            
            if corrected:
                corrected_step = step.copy()
                corrected_step["selector"] = corrected
                corrected_step["_original_selector"] = selector
                corrected_step["_auto_corrected"] = True
                
                logger.warning(f"Auto-corrected hallucinated selector: {selector} → {corrected}")
                return corrected_step, True
        
        # No correction possible
        return step, False
    
    def validate_step_batch(self, steps: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
        """
        Validate and correct a batch of test steps.
        
        Args:
            steps: List of test step dictionaries
            
        Returns:
            Tuple of (corrected_steps, correction_count)
        """
        corrected_steps = []
        correction_count = 0
        
        for step in steps:
            corrected, was_corrected = self.validate_and_correct_step(step)
            corrected_steps.append(corrected)
            if was_corrected:
                correction_count += 1
        
        if correction_count > 0:
            logger.info(f"Validated {len(steps)} steps, auto-corrected {correction_count} selectors")
        
        return corrected_steps, correction_count


def get_input_field_selector_for_context(context: str, page_elements: Dict[str, Any] = None) -> Optional[str]:
    """
    Get the appropriate input field selector based on context.
    
    This function analyzes the context (e.g., "Type CH_MAT in Name field")
    and returns the correct selector from available page elements.
    
    Args:
        context: The instruction or description text
        page_elements: Current page elements
        
    Returns:
        The appropriate selector string, or None if not found
    """
    context_lower = context.lower()
    
    # Define field mappings based on context keywords (order matters: specific first)
    ag_grid_context = any(
        kw in context_lower
        for kw in (
            "product code",
            "product name",
            "product field",
            "price field",
            "currency field",
            "manage data",
            "add row",
            "row option",
            "product table",
            "ag-grid",
            "p000",
        )
    )

    field_mappings = [
        # AG-Grid Manage Data add-row dialog (Product Table) — specific phrases only
        (
            ["product code field", "in product code field", "enter product code"],
            "ag-grid-row-form-CH_PCODE",
        ),
        (
            ["product name field", "product field", "in product field"],
            "ag-grid-row-form-CH_PROD",
        ),
        (
            ["price field", "in price field", "enter price"],
            "ag-grid-row-form-KF_PRICE",
        ),
        (
            ["currency field", "in currency field", "enter currency"],
            "ag-grid-row-form-UN_CURR",
        ),
        # Inspector / modelling canvas name field (default for "name field")
        (
            [
                "name field",
                "in name field",
                "in the name field",
                "enter name",
                "technical name",
                "field name",
                "characteristic name",
                "inspector name",
            ],
            "field-input",
        ),
        # Description field patterns
        (
            ["description field", "in description", "description input", "in the description"],
            "inspector-description-input",
        ),
        # Search field patterns
        (["search", "search field", "search box"], "search-input"),
    ]
    
    for patterns, test_id in field_mappings:
        for pattern in patterns:
            if pattern in context_lower:
                if test_id.startswith("ag-grid-row-form") and not ag_grid_context:
                    continue
                if test_id == "field-input" and ag_grid_context:
                    continue
                selector = f"[data-test-id='{test_id}']"
                
                # Verify it exists in page elements if provided
                if page_elements:
                    validator = SelectorValidator(page_elements)
                    if validator.is_selector_valid(selector):
                        return selector
                    # If not found, try to find similar
                    similar = validator.find_similar_selector(selector, context)
                    if similar:
                        return similar
                else:
                    return selector
    
    return None


def create_validated_step(
    action: str,
    description: str,
    page_elements: Dict[str, Any],
    selector: str = None,
    value: str = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Create a test step with validated selector.
    
    This function ensures the selector is valid before creating the step.
    If the provided selector is invalid, it attempts to find a valid alternative.
    
    Args:
        action: The action type (click, type, etc.)
        description: Step description
        page_elements: Current page elements
        selector: Optional selector (will be validated)
        value: Optional value for type actions
        **kwargs: Additional step parameters
        
    Returns:
        Test step dictionary with validated selector
    """
    step = {
        "action": action,
        "description": description,
    }
    
    if value:
        step["value"] = value
    
    # Add any extra kwargs
    step.update(kwargs)
    
    if selector:
        validator = SelectorValidator(page_elements)
        
        # Validate the provided selector
        if validator.is_selector_valid(selector):
            step["selector"] = selector
        else:
            # Try to find a valid alternative
            corrected = validator.find_similar_selector(selector, description)
            if corrected:
                step["selector"] = corrected
                step["_original_selector"] = selector
                step["_auto_corrected"] = True
                logger.info(f"Created step with corrected selector: {selector} → {corrected}")
            else:
                # Use the original but log a warning
                step["selector"] = selector
                logger.warning(f"Could not validate selector: {selector}")
    
    return step
