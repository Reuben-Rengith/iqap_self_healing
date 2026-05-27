"""
Instruction Parser

Helper functions for parsing and expanding user test instructions.
"""
import re
import logging
from typing import List


logger = logging.getLogger(__name__)


def _extract_shared_trailing_context(items_str: str) -> tuple[str, str]:
    """
    Split a comma-separated item list from shared trailing context.

    This fixes instructions like:
    - "Select Product Code, Material Code, Request Order inside the expanded 'Product Table 1'"
      so the trailing group context is preserved for ALL expanded items.
    """
    if not items_str:
        return items_str, ""

    context_patterns = [
        r"^(.*?)(\s+(?:inside|within|in)\s+(?:the\s+)?expanded\s+['\"][^'\"]+['\"])\s*$",
        r"^(.*?)(\s+(?:inside|within|in)\s+(?:the\s+)?expanded\s+[A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,5})\s*$",
        r"^(.*?)(\s+(?:inside|within|in)\s+['\"][^'\"]+['\"])\s*$",
        r"^(.*?)(\s+(?:inside|within|in|from|on)\s+(?:the\s+)?(?:canvas|palette))\s*$",
        r"^(.*?)(\s+(?:in|from|on)\s+(?:the\s+)?(?:main\s+diagram|diagram\s+area|sidebar))\s*$",
    ]

    for pattern in context_patterns:
        match = re.match(pattern, items_str, re.IGNORECASE)
        if not match:
            continue

        list_part = match.group(1).strip().rstrip(",")
        shared_context = match.group(2).strip()
        if "," in list_part or " and " in list_part.lower():
            return list_part, f" {shared_context}"

    return items_str, ""


def _expand_enter_as_instruction(instruction: str) -> List[str]:
    """
    Expand compound "enter X as Y and Z as W" instructions into separate type instructions.
    
    Examples:
    - "In the popup dialog, enter product code as P0001 and name as SHOE and Price as 7500"
      → ["Enter P0001 in product code field", "Enter SHOE in name field", "Enter 7500 in Price field"]
    - "Enter username as john and password as secret123"
      → ["Enter john in username field", "Enter secret123 in password field"]
    - "Type name as John and age as 25 and email as test@test.com"
      → ["Type John in name field", "Type 25 in age field", "Type test@test.com in email field"]
    
    Args:
        instruction: Instruction that might contain "field as value" patterns
        
    Returns:
        List of expanded instructions, or None if no expansion needed
    """
    lower_instr = instruction.lower()
    
    # Check if this is an "enter/type/fill" instruction with "as" pattern
    if not any(verb in lower_instr for verb in ['enter ', 'type ', 'fill ', 'input ']):
        return None  # Not applicable
    
    if ' as ' not in lower_instr:
        return None  # No "X as Y" pattern
    
    # Pattern: "field as value" pairs separated by "and"
    # e.g., "product code as P0001 and name as SHOE and Price as 7500"
    # We need to extract each "field as value" pair
    
    # Remove prefix like "In the popup dialog," or "In the form,"
    working_text = instruction
    prefix_patterns = [
        r'^[Ii]n\s+the\s+(?:new\s+)?(?:popup\s+)?(?:dialog|modal|form|window|panel)[,:]?\s*',
        r'^[Oo]n\s+the\s+(?:popup\s+)?(?:dialog|modal|form|window|panel)[,:]?\s*',
        r'^[Ww]ithin\s+the\s+(?:popup\s+)?(?:dialog|modal|form|window|panel)[,:]?\s*',
    ]
    for pattern in prefix_patterns:
        working_text = re.sub(pattern, '', working_text)
    
    # Now extract the action verb (enter/type/fill)
    action_match = re.match(r'^(enter|type|fill|input)\s+', working_text, re.IGNORECASE)
    if not action_match:
        return None
    
    action_verb = action_match.group(1).capitalize()  # "Enter", "Type", etc.
    field_value_text = working_text[action_match.end():]
    
    # Split by " and " to get individual "field as value" pairs
    # But be careful not to split on "and" that might be part of field names
    pairs = re.split(r'\s+and\s+', field_value_text, flags=re.IGNORECASE)
    
    if len(pairs) < 2:
        return None  # No multiple pairs to expand
    
    expanded = []
    for pair in pairs:
        pair = pair.strip()
        if not pair:
            continue
        
        # Parse "field as value" pattern
        as_match = re.match(r'^(.+?)\s+as\s+(.+)$', pair, re.IGNORECASE)
        if as_match:
            field_name = as_match.group(1).strip()
            value = as_match.group(2).strip()
            # Generate a proper instruction: "Enter <value> in <field> field"
            expanded.append(f"{action_verb} {value} in {field_name} field")
        else:
            # Doesn't match pattern - might be a continuation, skip it
            continue
    
    if len(expanded) >= 2:
        logger.info(f"Expanded compound 'enter X as Y' instruction into {len(expanded)} separate instructions:")
        for i, exp in enumerate(expanded):
            logger.info(f"   {i+1}. {exp}")
        return expanded
    
    return None  # Not enough pairs to expand


def _expand_multi_item_instruction(instruction: str) -> List[str]:
    """
    Expand a single instruction that mentions multiple items into separate instructions.
    
    Examples:
    - "Click checkboxes of Product Code, Product, Price, Currency" 
      → ["Click checkbox of Product Code", "Click checkbox of Product", "Click checkbox of Price", "Click checkbox of Currency"]
    - "Select Material Code, Product Code, and Product"
      → ["Select Material Code", "Select Product Code", "Select Product"]
    - "Click Save and Activate button" 
      → ["Click Save and Activate button"] (NOT expanded - "and" is part of button name)
    - "In the popup, enter product code as P0001 and name as SHOE"
      → ["Enter P0001 in product code field", "Enter SHOE in name field"]
    
    Args:
        instruction: Single instruction that might contain multiple items
        
    Returns:
        List of expanded instructions (or single item list if no expansion needed)
    """
    # First, try to expand "enter X as Y and Z as W" compound instructions
    enter_expanded = _expand_enter_as_instruction(instruction)
    if enter_expanded:
        return enter_expanded
    
    lower_instr = instruction.lower()
    
    # Patterns that indicate multi-item instructions (action word + "of" or directly listing items)
    multi_item_patterns = [
        # "click checkboxes of A, B, C" or "click checkbox of A, B, C"
        (r'^(.*?click\s+checkbox(?:es)?\s+(?:of|for)\s*)(.+)$', 'Click checkbox of '),
        # "select checkboxes of A, B, C"
        (r'^(.*?select\s+checkbox(?:es)?\s+(?:of|for)\s*)(.+)$', 'Select checkbox of '),
        # "check A, B, C checkboxes"
        (r'^(.*?check\s+)(.+?)(\s+checkbox(?:es)?.*?)$', 'Check ', ' checkbox'),
        # "select columns A, B, C" or "choose columns A, B, C"
        (r'^(.*?(?:select|choose)\s+columns?\s+)(.+)$', 'Select column '),
        # "click columns A, B, C"
        (r'^(.*?click\s+columns?\s+)(.+)$', 'Click column '),
        # "select fields A, B, C"
        (r'^(.*?(?:select|choose)\s+fields?\s+)(.+)$', 'Select field '),
        # "select A, B, C" (generic - but only if it looks like a list of items)
        (r'^(.*?(?:select|choose|check|tick)\s+)(.+)$', None),  # Special handling below
    ]
    
    # Skip expansion if "and" appears to be part of a button name
    # e.g., "Save and Activate" should NOT be split
    button_name_patterns = [
        r'button$',
        r'btn$', 
        r'link$',
        r'\s+button\s*$',
    ]
    
    for pattern, prefix, *suffix in [(p[0], p[1], p[2] if len(p) > 2 else '') for p in multi_item_patterns]:
        match = re.match(pattern, instruction, re.IGNORECASE)
        if match:
            if len(match.groups()) >= 2:
                items_part = match.group(2) if len(match.groups()) == 2 else match.group(2)
                suffix_part = suffix[0] if suffix else ''
                
                # Check if this looks like a button name with "and" (e.g., "Save and Activate button")
                if ' and ' in items_part.lower():
                    # Count commas - if there are commas, it's likely a list
                    # If no commas but has "and", check if it ends with button/link indicators
                    if ',' not in items_part:
                        # "Save and Activate button" - NOT a list, it's one button name
                        if any(re.search(bp, instruction, re.IGNORECASE) for bp in button_name_patterns):
                            return [instruction]  # Don't expand
                        # "A and B" without commas - could be just two items, expand only if clearly a list
                        # For safety, if no commas and single "and", don't expand unless explicitly clear
                        words_after_and = items_part.lower().split(' and ')
                        if len(words_after_and) == 2:
                            # Check if these look like field names vs button name
                            # Field names are typically short and don't have "button" word
                            first_part = words_after_and[0].strip()
                            second_part = words_after_and[1].strip()
                            # If second part has multiple words ending with button/link, don't split
                            if len(second_part.split()) > 1 and any(bp_word in second_part.lower() for bp_word in ['button', 'btn', 'link', 'icon']):
                                return [instruction]
                
                # Preserve shared trailing context like:
                # "A, B, C inside the expanded 'Group Name'"
                items_part, shared_context = _extract_shared_trailing_context(items_part)

                # Parse the items - split by comma and handle "and"
                items = _parse_item_list(items_part)
                
                if len(items) > 1:
                    # We have multiple items - expand!
                    expanded = []
                    for item in items:
                        item = item.strip()
                        if item:
                            if prefix:
                                expanded.append(f"{prefix}{item}{suffix_part}{shared_context}".strip())
                            else:
                                # Generic select pattern - reconstruct
                                action_word = match.group(1).strip()
                                expanded.append(f"{action_word}{item}{suffix_part}{shared_context}".strip())
                    
                    if expanded:
                        logger.info(f"Expanded multi-item instruction into {len(expanded)} separate instructions:")
                        for i, exp in enumerate(expanded):
                            logger.info(f"   {i+1}. {exp}")
                        return expanded
    
    # No expansion needed
    return [instruction]


def _parse_item_list(items_str: str) -> List[str]:
    """
    Parse a string containing a list of items separated by commas and/or "and".
    
    Examples:
    - "A, B, C, D" → ["A", "B", "C", "D"]
    - "A, B, and C" → ["A", "B", "C"]
    - "A and B" → ["A", "B"]
    - "Product Code, Product, Price, Currency" → ["Product Code", "Product", "Price", "Currency"]
    
    Args:
        items_str: String containing comma/and separated items
        
    Returns:
        List of individual items
    """
    # Replace " and " with comma for uniform splitting
    # But be careful: "Save and Activate" should stay together if it's a button name
    normalized = re.sub(r',?\s+and\s+', ', ', items_str, flags=re.IGNORECASE)
    
    # Split by comma
    items = [item.strip() for item in normalized.split(',')]
    
    # Filter out empty items
    items = [item for item in items if item]
    
    return items


def parse_instructions_to_list(instructions: str) -> List[str]:
    """
    Parse user instructions into a clean, indexed list.
    
    Handles various formats:
    - Numbered lists (1. 2. 3.)
    - Bullet points (- * •)
    - Plain newline-separated instructions
    - Section headers (ignored)
    - Multi-item instructions (expanded into separate instructions)
    
    Args:
        instructions: Raw instruction string from user
        
    Returns:
        List of individual instruction strings (cleaned and expanded)
    """
    if not instructions:
        return []
    
    instruction_list = []
    
    # Section header patterns to skip (these are not actionable instructions)
    header_patterns = [
        r'^(select|navigate|go to|section|step)\s*\d*\s*:',  # "Select Node:", "Step 1:", etc.
        r'^#{1,3}\s',  # Markdown headers
        r'^\[.*\]$',   # [Section headers]
        r'^---+$',     # Horizontal rules
        r'^in the\s+.*\s*(dialog|modal|popup|form|section|panel|window)\s*:?\s*$',  # "In the Add Node dialog:", "In the Login modal:"
        r'^(within|inside|on the|for the)\s+.*\s*(dialog|modal|popup|form|section|panel|window)\s*:?\s*$',  # "Within the dialog:", "Inside the modal:"
    ]
    
    for line in instructions.strip().split('\n'):
        line = line.strip()
        
        # Skip empty lines
        if not line:
            continue
        
        # Skip section headers
        is_header = False
        for pattern in header_patterns:
            if re.match(pattern, line, re.IGNORECASE):
                is_header = True
                break
        if is_header:
            continue
        
        # Remove numbering: "1.", "2)", "1:", etc.
        cleaned = re.sub(r'^[\d]+[.\):\-]\s*', '', line)
        
        # Remove bullet points: "- ", "* ", "• ", "> "
        cleaned = re.sub(r'^[-•*>]\s*', '', cleaned)
        
        # Skip if nothing meaningful left
        cleaned = cleaned.strip()
        if not cleaned:
            continue
        
        # Skip lines that look like headers after cleaning (e.g., "In the Add Node dialog:")
        # Increased word limit from 4 to 7 to catch longer section headers
        if cleaned.endswith(':') and len(cleaned.split()) <= 7:
            continue
        
        # Skip lines that are just contextual phrases without actions
        # These start with prepositions and describe a context, not an action
        context_phrases = ['in the', 'within the', 'inside the', 'on the', 'for the', 'from the', 'at the']
        lower_cleaned = cleaned.lower()
        if any(lower_cleaned.startswith(phrase) for phrase in context_phrases):
            # But only skip if it DOESN'T contain action verbs!
            # Lines like "In the popup dialog, enter product code..." have action verbs and should NOT be skipped
            action_verbs = ['enter', 'type', 'click', 'select', 'choose', 'fill', 'input', 'set', 'write', 'add', 'check', 'uncheck', 'toggle', 'drag', 'drop', 'press', 'submit', 'save', 'delete', 'remove', 'clear']
            has_action_verb = any(verb in lower_cleaned for verb in action_verbs)
            
            if has_action_verb:
                # This line has an action verb - it's an instruction, not just a context header
                # Don't skip it! Process it normally.
                pass
            else:
                # No action verb - check if it's just a context header
                context_indicators = ['dialog', 'modal', 'popup', 'form', 'section', 'panel', 'window', 'page', 'screen']
                if any(indicator in lower_cleaned for indicator in context_indicators):
                    continue
        
        # Expand multi-item instructions into separate instructions
        # e.g., "Click checkboxes of A, B, C" → 3 separate instructions
        expanded_instructions = _expand_multi_item_instruction(cleaned)
        instruction_list.extend(expanded_instructions)
    
    return instruction_list


__all__ = [
    "_expand_enter_as_instruction",
    "_expand_multi_item_instruction",
    "_extract_shared_trailing_context",
    "_parse_item_list",
    "parse_instructions_to_list",
]
