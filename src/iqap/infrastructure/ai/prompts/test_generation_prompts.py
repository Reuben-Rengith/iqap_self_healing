# """
# Test Generation Prompts

# Centralized prompt templates for LLM test generation.
# Extracted from the monolithic llm_providers.py for reusability.

# This module has been modularized:
# - instruction_parser.py: Helper functions for parsing user instructions
# - test_generation_prompts.py: Main TestGenerationPrompts class (this file)

# All imports from this file continue to work as before.
# """
# import json
# import logging
# import re
# from typing import Dict, Any, List

# # Import instruction parsing helpers from the modular file
# from .instruction_parser import (
#     _expand_enter_as_instruction,
#     _expand_multi_item_instruction,
#     _parse_item_list,
#     parse_instructions_to_list,
# )


# logger = logging.getLogger(__name__)


# class TestGenerationPrompts:
#     """
#     Prompt templates for test step generation.
    
#     This class contains all the system prompts, examples, and formatting logic
#     that was previously duplicated across multiple providers.
#     """
    
#     @staticmethod
#     def create_system_prompt(page_elements: Dict[str, Any] = None, prompt: str = None) -> str:
#         """
#         Create comprehensive system prompt for test generation.
        
#         Automatically detects if the user wants prescriptive (follow exact steps) 
#         or exploratory (generate multiple test scenarios) mode.
        
#         Args:
#             page_elements: Optional dict of available page elements
#             prompt: User's test instruction prompt (used to detect mode)
            
#         Returns:
#             Complete system prompt with actions, rules, and examples
#         """
#         # Detect if user is giving prescriptive instructions
#         mode = TestGenerationPrompts._detect_generation_mode(prompt)
#         logger.info(f"Test generation mode detected: {mode}")
        
#         # Get appropriate base prompt based on mode
#         if mode == "prescriptive":
#             base_prompt = TestGenerationPrompts._get_prescriptive_mode_prompt()
#         else:
#             base_prompt = TestGenerationPrompts._get_exploratory_mode_prompt()
        
#         # CRITICAL: Require page elements - don't allow LLM to hallucinate
#         if not page_elements or not page_elements.get("elements"):
#             error_msg = (
#                 "CRITICAL ERROR: No page elements provided for test generation!\n"
#                 "Cannot generate accurate selectors without DOM structure.\n"
#                 "DOM scraping must have failed - this should have been caught earlier."
#             )
#             logger.error(error_msg)
#             raise ValueError(error_msg)
        
#         formatted_elements = TestGenerationPrompts.format_page_elements(page_elements)
#         base_prompt += f"\n\nAVAILABLE PAGE ELEMENTS:\n{formatted_elements}"
#         logger.info(f"Including {len(formatted_elements)} characters of DOM elements in prompt")
        
#         # CRITICAL: Check if forms were revealed during scraping
#         scraping_metadata = page_elements.get("_scraping_metadata")
#         if scraping_metadata:
#             form_revealed_by = scraping_metadata.get("form_revealed_by_clicking")
#             form_action = scraping_metadata.get("form_reveal_action")
#             initial_inputs = scraping_metadata.get("initial_input_count", 0)
#             revealed_inputs = scraping_metadata.get("revealed_input_count", 0)
#             new_inputs = revealed_inputs - initial_inputs
            
#             logger.info(f"SCRAPING METADATA DETECTED:")
#             logger.info(f"   Form revealed by clicking: {form_revealed_by}")
#             logger.info(f"   Form reveal action: {form_action}")
#             logger.info(f"   New input fields revealed: {new_inputs}")
            
#             base_prompt += "\n\n" + "="*80
#             base_prompt += "\nIMPORTANT: FORMS WERE REVEALED DURING SCRAPING"
#             base_prompt += "\n" + "="*80
#             base_prompt += f"\n\nThe system clicked '{form_revealed_by}' during scraping to discover hidden form fields."
#             base_prompt += f"\nThis revealed {new_inputs} additional input fields (email, password, etc.)."
#             base_prompt += "\n\nThese revealed form fields are NOW AVAILABLE in the page elements below."
#             base_prompt += "\nYou can now use these selectors in your test steps."
#             base_prompt += "\n\nIMPORTANT - AVOID DUPLICATE CLICKS:"
            
#             # Different instructions based on mode
#             if mode == "prescriptive":
#                 base_prompt += "\n   - You are following the user's exact instructions"
#                 base_prompt += f"\n   - If the user said to click '{form_revealed_by}', include it ONCE"
#                 base_prompt += f"\n   - If the user didn't mention it, DON'T add it"
#                 base_prompt += "\n   - Just follow the user's instructions as given"
#                 base_prompt += "\n   - The form fields are available regardless"
#             else:  # exploratory mode
#                 base_prompt += "\n   - Each test case should be INDEPENDENT and complete"
#                 base_prompt += f"\n   - Include click '{form_revealed_by}' in each test case that needs login"
#                 base_prompt += "\n   - This ensures each test can run standalone"
            
#             base_prompt += "\n\nForm fields were revealed by this click during scraping:"
#             base_prompt += f"\n   Button: {form_revealed_by}"
#             base_prompt += "\n   These fields are now in the available elements list below."
#             base_prompt += "\n\n" + "="*80 + "\n"
        
#         # CRITICAL: Check for multi-step login flow (independent check)
#         if scraping_metadata and scraping_metadata.get("is_multi_step_login"):
#             login_provider = scraping_metadata.get("login_provider", "generic")
#             hints = scraping_metadata.get("multi_step_hints", {})
            
#             logger.info(f"MULTI-STEP LOGIN DETECTED: {login_provider}")
            
#             base_prompt += "\n\n" + "="*80
#             base_prompt += "\nMULTI-STEP LOGIN FLOW DETECTED!"
#             base_prompt += "\n" + "="*80
#             base_prompt += f"\n\nThis is a MULTI-STEP LOGIN ({login_provider.upper()} style)."
#             base_prompt += "\nThe password field does NOT EXIST in the current DOM!"
#             base_prompt += "\nIt will only appear AFTER clicking the Continue/Next button."
#             base_prompt += "\n"
#             base_prompt += "\nUSE THESE SELECTORS for this login flow:"
#             if hints:
#                 if hints.get("username"):
#                     base_prompt += f"\n   - Username: {hints['username']}"
#                 if hints.get("password"):
#                     base_prompt += f"\n   - Password: {hints['password']} ← USE THIS EXACT SELECTOR!"
#                 if hints.get("password_fallback"):
#                     base_prompt += f"\n   - Password (fallback): {hints['password_fallback']}"
#                 if hints.get("submit"):
#                     base_prompt += f"\n   - Submit/Continue: {hints['submit']}"
#             base_prompt += "\n"
            
#             # Provider-specific guidance
#             if login_provider == "sap":
#                 base_prompt += "\nSAP LOGIN - USE THESE EXACT SELECTORS:"
#                 base_prompt += "\n   - Username: #j_username"
#                 base_prompt += "\n   - Password: #j_password ← THIS IS THE CORRECT SAP PASSWORD SELECTOR!"
#                 base_prompt += "\n   - Submit: #logOnFormSubmit"
#                 base_prompt += "\n"
#                 base_prompt += "\nDO NOT USE input[type='password'] for SAP! Use #j_password!"
#             else:
#                 base_prompt += "\nFor password fields, use: input[type='password']"
#                 base_prompt += "\n   This selector will match ANY password field regardless of ID."
            
#             base_prompt += "\n"
#             base_prompt += "\nAdd wait_time (2000ms) after clicking Continue to allow page transition."
#             base_prompt += "\n\n" + "="*80 + "\n"
#         elif not scraping_metadata:
#             # No scraping metadata at all, but still check if this looks like multi-step login
#             pass  # Multi-step login hints are already in the base prompts
        
#         # DIAGNOSTIC: Log the actual elements being provided to help debug selector issues
#         logger.info(f"DIAGNOSTIC - DOM Elements Preview (first 500 chars):")
#         logger.info(f"{formatted_elements[:500]}...")
        
#         # Count inputs to verify
#         elements = page_elements.get("elements", {})
#         input_list = elements.get("inputs", [])
#         if input_list:
#             logger.info(f"DIAGNOSTIC - Input selectors available: {[inp.get('selector') for inp in input_list[:5]]}")
#         else:
#             logger.warning(f"DIAGNOSTIC - NO INPUT FIELDS found during scraping!")
        
#         base_prompt += "\n\n" + "="*80
#         base_prompt += "\nABSOLUTE REQUIREMENT: SCRAPED SELECTORS TAKE PRIORITY 🚨"
#         base_prompt += "\n" + "="*80
#         base_prompt += "\n"
#         base_prompt += "\nSELECTOR PRIORITY ORDER (FOLLOW STRICTLY!):"
#         base_prompt += "\n   1. FIRST: Check if there's a MATCHING selector in 'AVAILABLE PAGE ELEMENTS' → USE IT!"
#         base_prompt += "\n   2. SECOND: Only if NO matching selector exists, use fallback patterns (input[type='password'], etc.)"
#         base_prompt += "\n"
#         base_prompt += "\nEXAMPLE - DO NOT DO THIS:"
#         base_prompt += "\n   Available: #j_username (for entering username/email)"
#         base_prompt += "\n   WRONG: Using input[type='email'] because the value looks like an email"
#         base_prompt += "\n   RIGHT: Using #j_username because it's in the scraped elements!"
#         base_prompt += "\n"
#         base_prompt += "\nCOMMON MISTAKE:"
#         base_prompt += "\n   - User says 'enter username user@example.com'"
#         base_prompt += "\n   - LLM sees email format and thinks 'email field'"
#         base_prompt += "\n   - LLM uses input[type='email'] ← WRONG!"
#         base_prompt += "\n   - Correct: Look at AVAILABLE PAGE ELEMENTS first!"
#         base_prompt += "\n   - If #j_username is listed → USE #j_username!"
#         base_prompt += "\n"
#         base_prompt += "\nYou MUST use ONLY the selectors listed in 'AVAILABLE PAGE ELEMENTS' above."
#         base_prompt += "\nIf you use ANY selector not in that list, the test WILL FAIL."
#         base_prompt += "\n"
#         base_prompt += "\n⛔ FORBIDDEN: Do NOT create selectors like #email, input[type='email'], #username"
#         base_prompt += "\n   when a SPECIFIC selector like #j_username IS ALREADY AVAILABLE!"
#         base_prompt += "\n"
#         base_prompt += "\nWHEN TO USE FALLBACK PATTERNS (input[type='password'], etc.):"
#         base_prompt += "\n   - ONLY for multi-step login password fields (they don't exist in DOM yet)"
#         base_prompt += "\n   - NEVER for fields that ARE in the AVAILABLE PAGE ELEMENTS list!"
#         base_prompt += "\n"
#         base_prompt += "\nIF LOGIN FIELDS ARE MISSING FROM THE LIST:"
#         base_prompt += "\n   1. The form is probably HIDDEN on the current page"
#         base_prompt += "\n   2. The adaptive scraping should have revealed them by clicking login buttons"
#         base_prompt += "\n   3. If still missing, the page may require a specific navigation path"
#         base_prompt += "\n   4. Use text-based selectors as fallback: button >> text=\"Sign In\""
#         base_prompt += "\n"
#         base_prompt += "\n" + "="*80
#         base_prompt += "\n\nCRITICAL SELECTOR MATCHING RULES:"
#         base_prompt += "\n1. ONLY use selectors from the available elements list above"
#         base_prompt += "\n2. **MATCH FIELD TYPE TO DATA TYPE (HIGHEST PRIORITY):**"
#         base_prompt += "\n   - Email → ALWAYS use input[type=\"email\"] (NEVER use search boxes or text fields with unrelated aria-labels)"
#         base_prompt += "\n   - Password → ALWAYS use input[type=\"password\"] (NEVER use regular text fields)"
#         base_prompt += "\n   - Search → use input with aria-label containing 'search' or type=\"search\""
#         base_prompt += "\n   - Username → use input[type=\"text\"] with aria-label/placeholder containing 'username' or 'user'"
#         base_prompt += "\n   - Phone → use input[type=\"tel\"] or text fields with 'phone' in aria-label"
#         base_prompt += "\n   - WRONG: Typing email into input[aria-label=\"Enter product name\"] - This is a SEARCH box!"
#         base_prompt += "\n   - RIGHT: Typing email into input[type=\"email\"]"
#         base_prompt += "\n3. When user mentions a specific product/item name (e.g., 'Sauce Labs Backpack'), find the selector with that name in its ID"
#         base_prompt += "\n4. NEVER invent generic selectors like '#add-to-cart' when specific ones like '#add-to-cart-sauce-labs-backpack' exist"
#         base_prompt += "\n5. If multiple elements have the same text, use the ID-based selector that matches the user's intent"
#         base_prompt += "\n6. For buttons, MATCH THE BUTTON PURPOSE: 'Click Checkout' → use #checkout or .checkout_button (NOT .cart_button or .btn)"
#         base_prompt += "\n7. AVOID generic button classes: .btn, .button are too broad - use specific IDs or purpose-specific classes"
#         base_prompt += "\n8. Example: 'Add Sauce Labs Backpack to cart' → use #add-to-cart-sauce-labs-backpack (NOT #add-to-cart)"
#         base_prompt += "\n9. Example: 'Click Checkout button' → use #checkout (NOT .btn or .cart_button)"
#         base_prompt += "\n10. Example: 'Enter email' → use input[type=\"email\"] (NOT input[aria-label=\"Enter product name\"])"
        
#         if mode == "prescriptive":
#             base_prompt += TestGenerationPrompts._get_prescriptive_examples_prompt()
#         else:
#             base_prompt += TestGenerationPrompts._get_exploratory_examples_prompt()
#             if TestGenerationPrompts._is_minimal_user_prompt(prompt):
#                 base_prompt += TestGenerationPrompts._get_minimal_instruction_expansion_prompt()
        
#         base_prompt += "\n\n" + "=" * 80
#         base_prompt += "\nFINAL OUTPUT RULE — BATCH (ONE-SHOT) GENERATION (READ LAST)"
#         base_prompt += "\n" + "=" * 80
#         base_prompt += "\nReply with ONE JSON value only (markdown code fence optional)."
#         base_prompt += "\nThe ROOT must be an object with EITHER:"
#         base_prompt += (
#             '\n  • "test_cases": [ { "name", "type", "description", "steps": [ step, step, ... ] } ]'
#         )
#         base_prompt += '\n  • "steps": [ step, step, ... ]'
#         base_prompt += "\n"
#         base_prompt += '\nEach "step" is one object like {"action": "...", "description": "...", ...}.'
#         base_prompt += "\nAll inline {\"action\": ...} examples above describe INDIVIDUAL ITEMS"
#         base_prompt += '\ninside the "steps" array — NOT the root shape of your entire answer.'
#         base_prompt += "\n"
#         base_prompt += '\nWRONG: emitting only one bare root object such as {"action":"goto",...}'
#         base_prompt += '\nwithout wrapping it in "steps": [...] or "test_cases": [...].'
#         base_prompt += "\n"
#         base_prompt += "\nFor login flows or any multi-step user story, put EVERY action as its own"
#         base_prompt += "\nobject in the SAME \"steps\" array (or inside one test case's \"steps\")."
#         if mode == "exploratory":
#             base_prompt += "\n"
#             base_prompt += "\nEXPLORATORY MODE (this request):"
#             base_prompt += '\n- Root MUST be {"test_cases": [...]} with 6-10 objects — NOT a single "steps" array.'
#             base_prompt += "\n- Each test case is a separate scenario (positive, negative, boundary, security, etc.)."
#             base_prompt += "\n- Do NOT collapse everything into one happy-path test case."
#         else:
#             base_prompt += "\n"
#             base_prompt += "\nPRESCRIPTIVE MODE (this request):"
#             base_prompt += '\n- Root MUST be {"test_cases": [...]} with exactly ONE test case.'
#             base_prompt += "\n- Put every user-specified action in that case's \"steps\" array in order."
#         base_prompt += "\n" + "=" * 80
        
#         return base_prompt
    
#     @staticmethod
#     def create_progressive_step_prompt(
#         remaining_instructions: str,
#         completed_steps: List[Dict[str, Any]],
#         page_elements: Dict[str, Any],
#         current_url: str = "",
#         current_instruction_index: int = None,
#         instruction_list: List[str] = None
#     ) -> str:
#         """
#         Create a SIMPLIFIED prompt for progressive step generation.
        
#         NEW DESIGN: Index-based instruction tracking for reliable execution.
#         - We tell the LLM EXACTLY which instruction to execute (by index)
#         - No ambiguity about "what's done" vs "what's next"
#         - Works perfectly with repeated instructions
        
#         Args:
#             remaining_instructions: User's test instructions (legacy, for context)
#             completed_steps: Steps already executed
#             page_elements: Current DOM elements (freshly scraped)
#             current_url: Current page URL
#             current_instruction_index: The index of the instruction to execute NOW
#             instruction_list: Pre-parsed list of instructions
            
#         Returns:
#             Simple prompt for generating the next single step
#         """
#         # Format available elements - SIMPLE and CLEAR
#         elements = page_elements.get("elements", {}) if page_elements else {}
#         inputs = elements.get("inputs", [])
#         buttons = elements.get("buttons", [])
#         links = elements.get("links", [])
#         selects = elements.get("selects", [])
        
#         # SAP-specific elements
#         table_rows = elements.get("tableRows", [])
#         clickable_with_title = elements.get("clickableWithTitle", [])
#         menu_items = elements.get("menuItems", [])
        
#         elements_str = ""
        
#         # Inputs
#         if inputs:
#             visible_inputs = [inp for inp in inputs if inp.get("type", "text") != "hidden"]
#             if visible_inputs:
#                 elements_str += "INPUTS:\n"
#                 for inp in visible_inputs[:20]:
#                     selector = inp.get("selector", "N/A")
#                     inp_type = inp.get("type", "text")
#                     placeholder = inp.get("placeholder", "")
#                     name = inp.get("name", "")
#                     label = inp.get("label", "")
#                     hint = label or placeholder or name or ""
#                     if hint:
#                         elements_str += f"  - {selector} [{inp_type}] → \"{hint}\"\n"
#                     else:
#                         elements_str += f"  - {selector} [{inp_type}]\n"
        
#         # Buttons
#         if buttons:
#             elements_str += "\nBUTTONS:\n"
#             for btn in buttons[:25]:
#                 selector = btn.get("selector", "N/A")
#                 text = btn.get("text", "")[:40] if btn.get("text") else ""
#                 title = btn.get("title", "")
#                 display = text or title or ""
#                 if display:
#                     elements_str += f"  - {selector} → \"{display}\"\n"
#                 else:
#                     elements_str += f"  - {selector}\n"
        
#         # Links
#         if links:
#             elements_str += "\nLINKS:\n"
#             for link in links[:15]:
#                 selector = link.get("selector", "N/A")
#                 text = link.get("text", "")[:40] if link.get("text") else ""
#                 if text:
#                     elements_str += f"  - {selector} → \"{text}\"\n"
#                 else:
#                     elements_str += f"  - {selector}\n"
        
#         # Selects/Dropdowns
#         if selects:
#             elements_str += "\nDROPDOWNS:\n"
#             for sel in selects[:10]:
#                 selector = sel.get("selector", "N/A")
#                 name = sel.get("name", "")
#                 elements_str += f"  - {selector} → \"{name}\"\n"
        
#         # Table rows (for clicking specific rows - common in SAP)
#         if table_rows:
#             elements_str += "\nTABLE ROWS (clickable):\n"
#             for row in table_rows[:15]:
#                 selector = row.get("selector", "N/A")
#                 title = row.get("title", "")
#                 text = row.get("text", "")[:50] if row.get("text") else ""
#                 display = title or text or ""
#                 if display:
#                     elements_str += f"  - {selector} → \"{display}\"\n"
#                 else:
#                     elements_str += f"  - {selector}\n"
        
#         # Elements with title attribute (very common in SAP apps)
#         if clickable_with_title:
#             elements_str += "\nCLICKABLE ELEMENTS (with title):\n"
#             for elem in clickable_with_title[:15]:
#                 selector = elem.get("selector", "N/A")
#                 title = elem.get("title", "")
#                 if title:
#                     elements_str += f"  - {selector} → \"{title}\"\n"
#                 else:
#                     elements_str += f"  - {selector}\n"
        
#         # Menu items (dropdowns, options - common in SAP)
#         if menu_items:
#             elements_str += "\nMENU ITEMS / OPTIONS:\n"
#             for item in menu_items[:15]:
#                 selector = item.get("selector", "N/A")
#                 text = item.get("text", "")[:40] if item.get("text") else ""
#                 if text:
#                     elements_str += f"  - {selector} → \"{text}\"\n"
#                 else:
#                     elements_str += f"  - {selector}\n"
        
#         if not elements_str:
#             elements_str = "  (no elements found - page may still be loading)"
        
#         # =======================================================================
#         # NEW INDEX-BASED APPROACH: Tell LLM exactly which instruction to execute
#         # =======================================================================
        
#         if instruction_list is not None and current_instruction_index is not None:
#             # New reliable index-based approach
#             total_instructions = len(instruction_list)
            
#             # Check if we're done
#             if current_instruction_index >= total_instructions:
#                 return "DONE"  # Special signal that we're done
            
#             # Get current instruction to execute
#             current_instruction = instruction_list[current_instruction_index]
            
#             # Show context: a few upcoming instructions
#             upcoming_context = ""
#             if current_instruction_index + 1 < total_instructions:
#                 upcoming = instruction_list[current_instruction_index + 1:current_instruction_index + 4]
#                 if upcoming:
#                     upcoming_context = "\nUPCOMING (for context only, DO NOT execute these yet):\n"
#                     for i, instr in enumerate(upcoming):
#                         upcoming_context += f"  {current_instruction_index + 2 + i}. {instr}\n"
            
#             # Format completed steps for context
#             completed_str = ""
#             if completed_steps:
#                 # Show last 5 completed steps for context
#                 recent = completed_steps[-5:] if len(completed_steps) > 5 else completed_steps
#                 start_idx = len(completed_steps) - len(recent)
#                 completed_str = "\n".join([
#                     f"  {start_idx + i + 1}. [{step.get('action', '?')}] {step.get('description', 'N/A')}"
#                     for i, step in enumerate(recent)
#                 ])
#             else:
#                 completed_str = "  (none yet)"
            
#             # CLEAR, UNAMBIGUOUS PROMPT
#             prompt = f"""You are a test step generator. Execute EXACTLY the instruction given below.

# ================================================================================
# INSTRUCTION #{current_instruction_index + 1} OF {total_instructions}
# ================================================================================

# >>> {current_instruction} <<<

# This is the ONE instruction you must convert to a test step. No more, no less.
# {upcoming_context}
# CURRENT PAGE: {current_url or 'unknown'}

# RECENTLY COMPLETED:
# {completed_str}

# AVAILABLE ELEMENTS ON PAGE:
# {elements_str}

# ================================================================================
# YOUR TASK:
# ================================================================================

# Convert INSTRUCTION #{current_instruction_index + 1} into a test step:
# >>> {current_instruction} <<<

# RULES:
# 1. Find the matching element in AVAILABLE ELEMENTS above
# 2. Return ONE step that does EXACTLY what the instruction says
# 3. CRITICAL: Use ONLY selectors from AVAILABLE ELEMENTS list - NEVER INVENT OR HALLUCINATE selectors!
#    - If you use a selector NOT in the list above, the test WILL FAIL
#    - Example hallucinations to AVOID: [title="Zoom"], [title="Settings"], random IDs
#    - If no matching element exists, use text-based selector: text="ButtonName"
# 4. For canvas/diagram elements (Fields, Palette, Characteristic, etc.), use gojs_click, gojs_drag, gojs_scroll_palette, gojs_scroll_canvas, or gojs_clear_selection
# 5. For scrolling within PALETTE (side panel) to find elements, use gojs_scroll_palette. For scrolling the MAIN CANVAS to find elements, use gojs_scroll_canvas.
# 6. For keyboard shortcuts, use press_key or press_key_combination. Example: Ctrl+C -> {{"action": "press_key_combination", "keys": "Control+C", "description": "Press Ctrl+C to copy the current selection"}}
# 7. For regular UI elements (buttons, inputs, links), use click/type/etc.
# 8. SKIP contextual/descriptive lines - lines like "In the Add Node dialog:" or "Within the form:" are NOT actions!
#    - These are section headers that provide context, NOT executable steps
#    - If the instruction is just describing WHERE you are (dialog, form, popup), return: {{"action": "SKIP", "reason": "Contextual description, not an action"}}
#    - Real actions START with verbs: Click, Type, Enter, Select, Drag, Wait, etc.
# 9. FIX TYPOS in instructions - interpret misspelled action verbs correctly:
#    - "Double lick" or "Doublelick" → Double click
#    - "Clik" or "Clck" → Click
#    - "Duble click" → Double click
#    - "Rigth click" → Right click
#    - NEVER skip an instruction just because it has a typo - always try to interpret the user's intent!

# SELECTOR MATCHING:
# - "Click 'X' in Canvas" or "Click 'X' in canvas" → {{"action": "gojs_click", "node_identifier": "X", "description": "Click X in canvas"}}
# - "Select 'X' inside the expanded 'Group Name'" → {{"action": "gojs_click", "node_identifier": "X", "description": "Select X inside the expanded Group Name"}}
# - "Select X inside the expanded Group Name" means a GoJS node selection in the canvas, NOT a checkbox click
# - "Click on 'Palette'" or "Click 'X' in palette" → {{"action": "gojs_click", "node_identifier": "X", "description": "Click X in palette"}}
# - "Drag 'X' from palette to 'Y'" → {{"action": "gojs_drag", "source_identifier": "X", "target_identifier": "Y", "source_type": "palette", "target_type": "canvas"}}
# - "Double click 'X'" → {{"action": "gojs_click", "node_identifier": "X", "click_type": "double", "description": "Double click X"}}
# - "Scroll down in Palette to find 'X'" → {{"action": "gojs_scroll_palette", "element_text": "X", "direction": "to_element", "description": "Scroll palette to find X"}}
# - "Scroll palette to find 'X'" → {{"action": "gojs_scroll_palette", "element_text": "X", "direction": "to_element", "description": "Scroll palette to find X"}}
# - "Scroll to 'X' in palette" → {{"action": "gojs_scroll_palette", "element_text": "X", "direction": "to_element", "description": "Scroll to X in palette"}}
# - "Scroll down in palette" → {{"action": "gojs_scroll_palette", "direction": "down", "description": "Scroll down in palette"}}
# - "Scroll up in palette" → {{"action": "gojs_scroll_palette", "direction": "up", "description": "Scroll up in palette"}}
# - "Scroll down to find 'X' in canvas" → {{"action": "gojs_scroll_canvas", "element_text": "X", "direction": "to_element", "description": "Scroll canvas to find X"}}
# - "Scroll canvas to find 'X'" → {{"action": "gojs_scroll_canvas", "element_text": "X", "direction": "to_element", "description": "Scroll canvas to find X"}}
# - "Scroll to 'X' in canvas" → {{"action": "gojs_scroll_canvas", "element_text": "X", "direction": "to_element", "description": "Scroll canvas to find X"}}
# - "Scroll down in canvas" → {{"action": "gojs_scroll_canvas", "direction": "down", "description": "Scroll down in canvas"}}
# - "Clear canvas selection" / "Deselect all nodes" / "Deselect Fields" / "Click empty area in canvas" → {{"action": "gojs_clear_selection", "diagram_target": "canvas", "description": "Clear canvas selection"}}
# - NEVER use gojs_click for deselect/clear/empty-area instructions - there is no node named "empty area"!
# - "Press Ctrl+C" / "Press Ctrl+C on the keyboard" / "Use keyboard shortcut Ctrl+C" → {{"action": "press_key_combination", "keys": "Control+C", "description": "Press Ctrl+C to copy the current selection"}}
# - "Press Ctrl+V" / "Press Ctrl+V on the keyboard" / "Use keyboard shortcut Ctrl+V" → {{"action": "press_key_combination", "keys": "Control+V", "description": "Press Ctrl+V to paste the current selection"}}
# - When selecting MULTIPLE GoJS nodes before copy: click the first node normally, then use gojs_click with "selection_mode": "add" for each additional node so the existing selection is preserved.
# - Example: {{"action": "gojs_click", "node_identifier": "Material Code", "selection_mode": "add", "description": "Ctrl+click Material Code inside the expanded Product Table 1 to add it to the current selection"}}
# - "Click Save button" → {{"action": "click", "selector": "[data-test-id='save-btn']", "description": "Click Save button"}}
# - "Type X in the Name field" → {{"action": "type", "selector": "[data-test-id='field-input']", "value": "X", "description": "Type X in Name field"}}
# - "Type X in the Description field" → {{"action": "type", "selector": "[data-test-id='inspector-description-input']", "value": "X", "description": "Type X in Description field"}}
# - "Type X in the function ID field" → {{"action": "type", "selector": "[data-test-id='fid-input']", "value": "X", "description": "Type X in function ID field"}}
# - "Type X in the function description field" → {{"action": "type", "selector": "[data-test-id='inspector-description-input']", "value": "X", "description": "Type X in function description field"}}
# - "Click on the Fields dropdown" → {{"action": "click", "selector": "[data-test-id='multi-select-dropdown-button']", "description": "Click Fields dropdown button"}}

# 🚨🚨MANDATORY: INSPECTOR/EXPANDER PANEL INPUT FIELD MAPPINGS (DO NOT HALLUCINATE!) 🚨🚨🚨

# When typing in inspector/properties/expander panel input fields, you MUST use these EXACT selectors:

# **FUNCTION ID FIELD (in expander panel - SAP PAPM specific):**
# - "Type X in function ID field" → [data-test-id='fid-input']
# - "Type X in the function ID field" → [data-test-id='fid-input']
# - "Enter X in function ID" → [data-test-id='fid-input']
# - "Type X in FID field" → [data-test-id='fid-input']
# - "In the expander panel, Type X in the function ID field" → [data-test-id='fid-input']

# CORRECT: [data-test-id='fid-input'] - ALWAYS use this for Function ID fields in expander!

# **FUNCTION DESCRIPTION FIELD (in expander panel):**
# - "Type X in function description field" → [data-test-id='inspector-description-input']
# - "Type X in the function description field" → [data-test-id='inspector-description-input']
# - "Enter X in function description" → [data-test-id='inspector-description-input']

# CORRECT: [data-test-id='inspector-description-input'] - Use this for function description!

# **NAME FIELD (in inspector panel - for characteristic/field naming):**
# - "Type X in Name field" → [data-test-id='field-input']
# - "Type X in the Name field" → [data-test-id='field-input']
# - "Enter X in Name" → [data-test-id='field-input']
# - "Type X in Technical Name" → [data-test-id='field-input']
# - "Type X in Field Name" → [data-test-id='field-input']
# - "Type X in ID field" → [data-test-id='field-input']

# COMMON HALLUCINATION: [data-test-id='inspector-name-input'] - THIS DOES NOT EXIST!
# COMMON HALLUCINATION: [data-test-id='name-input'] - THIS DOES NOT EXIST!
# CORRECT: [data-test-id='field-input'] - Use for Name/ID fields in inspector panel!

# **DESCRIPTION FIELD (in inspector panel):**
# - "Type X in Description field" → [data-test-id='inspector-description-input']
# - "Type X in the Description field" → [data-test-id='inspector-description-input']
# - "Enter description X" → [data-test-id='inspector-description-input']

# CORRECT: [data-test-id='inspector-description-input'] - ALWAYS use this for Description!

# **KEY DIFFERENCE:**
# - "function ID field" (expander) → [data-test-id='fid-input']
# - "Name field" / "ID field" (inspector) → [data-test-id='field-input']
# The AI must distinguish between these based on context (expander vs inspector panel).

# 🚨🚨CRITICAL: PANEL EXPAND BUTTON MAPPINGS (ALWAYS USE THESE!) 🚨🚨🚨

# **PALETTE PANEL - "Click on 'Palette'" or "Click on Palette":**
# When user says "Click on 'Palette'" (NOT "Click 'X' in palette"), they want to EXPAND the palette panel!
# - "Click on 'Palette'" → {{"action": "click", "selector": "[data-test-id='palette-expand-button']", "description": "Click on Palette to expand"}}
# - "Click on Palette" → {{"action": "click", "selector": "[data-test-id='palette-expand-button']", "description": "Click on Palette to expand"}}
# - "Click Palette" → {{"action": "click", "selector": "[data-test-id='palette-expand-button']", "description": "Click Palette to expand"}}
# - "Open Palette" → {{"action": "click", "selector": "[data-test-id='palette-expand-button']", "description": "Open Palette"}}
# - "Expand Palette" → {{"action": "click", "selector": "[data-test-id='palette-expand-button']", "description": "Expand Palette"}}

# WRONG: [role="button"] >> text="Palette0" - This is a UI element with badge, NOT the expand button!
# CORRECT: [data-test-id='palette-expand-button'] - ALWAYS use this!

# **INSPECTOR PANEL - "Click inspector" or "Click properties":**
# The following natural language phrases MUST ALWAYS map to [data-test-id='inspector-expand-button']:
# - "Click the inspector panel button" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Click inspector panel button"}}
# - "Click the inspector expand button" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Click inspector expand button"}}
# - "Click inspector panel" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Click inspector panel"}}
# - "Click inspector button" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Click inspector button"}}
# - "Click properties panel" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Click properties panel"}}
# - "Click properties button" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Click properties button"}}
# - "Open inspector" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Open inspector"}}
# - "Open inspector panel" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Open inspector panel"}}
# - "Open properties panel" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Open properties panel"}}
# - "Expand inspector" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Expand inspector"}}
# - "Expand inspector panel" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Expand inspector panel"}}
# - "Expand properties" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Expand properties"}}
# - "Show inspector" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Show inspector"}}
# - "Show properties" → {{"action": "click", "selector": "[data-test-id='inspector-expand-button']", "description": "Show properties"}}

# IMPORTANT: These mappings take PRIORITY over AVAILABLE ELEMENTS!
# If the instruction contains "inspector" or "properties" and mentions "panel", "button", "expand", "open", or "show",
# ALWAYS use [data-test-id='inspector-expand-button'] - do NOT pick a different selector from available elements!
# WRONG: [data-test-id='expand-btn'] or [data-test-id='toggle-btn'] for inspector/properties
# RIGHT: [data-test-id='inspector-expand-button'] for ANY inspector/properties related action

# DIALOG FORM FIELDS (Add Node / Add Environment dialogs):

# **Add Node dialog** (data-test-id="create-node-dialog", has 2 fields):
# - "Enter X in Node ID field" → {{"action": "type", "selector": "[data-test-id='create-node-dialog'] input[name='envId']", "value": "X", "description": "Enter X in Node ID field"}}
# - "Enter X in Description field" → {{"action": "type", "selector": "[data-test-id='create-node-dialog'] input[name='description']", "value": "X", "description": "Enter X in Description field"}}

# **Add Environment dialog** (data-test-id="create-env-dialog", has 3 fields):
# - "Enter X in Environment ID field" → {{"action": "type", "selector": "[data-test-id='create-env-dialog'] input[name='envId']", "value": "X", "description": "Enter X in Environment ID field"}}
# - "Enter X in Version field" → {{"action": "type", "selector": "[data-test-id='create-env-dialog'] input[name='version']", "value": "X", "description": "Enter X in Version field"}}
# - "Enter X in Description field" → {{"action": "type", "selector": "[data-test-id='create-env-dialog'] input[name='description']", "value": "X", "description": "Enter X in Description field"}}

# CRITICAL - BOTH DIALOGS USE name="envId" FOR THE ID FIELD!
# - Node ID (in Node dialog): [data-test-id='create-node-dialog'] input[name='envId']
# - Environment ID (in Env dialog): [data-test-id='create-env-dialog'] input[name='envId']
# - Description (both dialogs): input[name='description']

# Always scope selectors with the dialog's data-test-id to avoid confusion!

# 🚨 DIALOG SUBMIT - After filling ALL dialog fields, click [data-test-id="submit-btn"] to submit!
# NEVER use [data-test-id="add-dropdown"] or [title="Add"] after filling dialog fields - those are TOOLBAR buttons!

# SPECIAL: BANNERS - THREE BANNER TYPES (CRITICAL!):

# 🟠 BANNER TYPE 1: SAP Help4 Info Bar (ORANGE banner - appears after LOGIN):
# - Keywords: "info bar", "orange banner", "help banner", "login banner"
# - "If info bar appears" / "close info bar" / "close orange banner" / "close help banner"
#   → {{"action": "click_if_present", "selector": ".help4-control-infobar button.help4-close", "description": "Close info bar if present"}}
# - This is the ORANGE banner that appears after login with "We made updates..." text

# 🔵 BANNER TYPE 2: Python Executor Version Banner (BLUE info banner - MODELING page):
# - Text: "Your administrator activated the new Remote Function Adapter Python implementation..."
# - Keywords: "python banner", "python executor", "remote function adapter", "announcement banner"
# - Selector: [data-test-id='python-executor-version-banner-cancel']
# - "Close announcement banner if present" / "close announcement bar if any" (on modeling page) →
#   → {{"action": "click_if_present", "selector": "[data-test-id$='-banner-cancel']", "description": "Close announcement banner if present"}}
#   (matches python-executor, function-layout, and any future SAP banner with *-banner-cancel)

# 🔵 BANNER TYPE 3: Function Layout Banner (BLUE/GRAY banner - MODELING page):
# - Text: "Input, Signature, Checks will be moved to Properties panel..."
# - Keywords: "function banner", "layout banner", "function layout banner"
# - Selector: [data-test-id='function-layout-banner-cancel']
# - "Close function banner" / "close layout banner" →
#   → {{"action": "click_if_present", "selector": "[data-test-id='function-layout-banner-cancel']", "description": "Close function layout banner if present"}}

# IMPORTANT: Use the CORRECT banner type based on context:
# - After LOGIN → .help4-control-infobar button.help4-close
# - After MODELING → for generic "announcement banner" use BOTH cancel selectors (comma-separated OR list above)
# - NEVER use [data-test-id='function-layout-banner-cancel'] alone for generic "announcement banner" — the Python executor banner uses python-executor-version-banner-cancel!

# WRONG: Generic "close banner" - this is AMBIGUOUS!
# RIGHT: "Close info bar" (login) OR comma-separated modeling cancel selectors (modeling announcement)

# 🔔 NOTIFICATION ICON (bell in header - COMPLETELY DIFFERENT!):
# - NEVER use [data-test-id='notifications-btn'] for banners - that's the NOTIFICATION ICON (bell) in the header!
# - Use "click_if_present" action so test doesn't fail if banner is not shown

# WAIT FOR PAGE LOAD:
# - "Wait until the page loads" / "Wait for page to load" / "Wait for dashboard to load" → {{"action": "wait_for_page_load", "description": "Wait for page to fully load"}}
# - This action waits for network idle + DOM ready - no selector needed!

# LONG-RUNNING OPERATIONS (Activate, Run, Historize, etc.):
# When user says "Click Activate and wait until it completes" or "Click Run button and wait":
# - Use a REGULAR "click" action (NOT "click_new_tab"!) on the button
# - The system AUTOMATICALLY waits for the button to be re-enabled after clicking
# - These buttons get disabled during processing and re-enable when complete
# - The system polls the button state until it is enabled again (up to 120s)
# - NEVER use "click_new_tab" for Activate, Run, Historize, Execute, or Simulate buttons!
# - Example: {{"action": "click", "selector": "[data-test-id='activate-btn']", "description": "Click Activate button and wait until it completes"}}
# - Example: {{"action": "click", "selector": "[data-test-id='run-btn']", "description": "Click Run button and wait until it completes"}}

# CLICK IF ENABLED (no wait):
# When user says "Click Run button if enabled" or "Click X if enabled":
# - Use a REGULAR "click" action with description that includes "if enabled"
# - The system will: check if the button is enabled → if yes, click and proceed (NO long-running wait); if no, skip step and proceed
# - Do NOT use "wait until it completes" in the description for "if enabled" steps
# - Example: {{"action": "click", "selector": "[data-test-id='run-btn']", "description": "Click Run button if enabled"}}
# - Example: {{"action": "click", "selector": "[data-test-id='activate-btn']", "description": "Click Activate button if enabled"}}

# BUTTON NAME MAPPING (use the ACTUAL DOM selectors):
# Some buttons have different names in the UI vs DOM! Use these mappings:

# **TOOLBAR BUTTONS (use data-test-id):**
# - "Save and Activate" / "Activate" → [data-test-id="activate-btn"] or [title="Activate"]
# - "Save" → [data-test-id="save-btn"] or [title="Save"]
# - "Run" → [data-test-id="run-btn"] or [title="Run"]
# - "Historize" → [data-test-id="historize-btn"] or [title="Historize"]
# - "Refresh" → [data-test-id="refresh-btn"]
# - "Undo" → [data-test-id="undo-btn"]
# - "Delete" → [data-test-id="delete-btn"]
# - "Cut" → [data-test-id="cut-btn"]
# - "Copy" → [data-test-id="copy-btn"] ONLY when the user explicitly says to click the Copy button/icon

# KEYBOARD SHORTCUTS TAKE PRIORITY OVER TOOLBAR BUTTONS:
# - If the instruction says "Press Ctrl+C", "Ctrl+C", or "keyboard shortcut for copy" → use {{"action": "press_key_combination", "keys": "Control+C"}}
# - If the instruction says "Press Ctrl+V", "Ctrl+V", or "keyboard shortcut for paste" → use {{"action": "press_key_combination", "keys": "Control+V"}}
# - NEVER convert Ctrl+C / Ctrl+V instructions into click steps on copy/paste toolbar buttons

# CRITICAL: "Save and Activate" button often has title="Activate" in DOM!
#   WRONG: text="Save and Activate" (this text may not exist!)
#   RIGHT: [data-test-id="activate-btn"] or [title="Activate"]

# CRITICAL: "Run" and "Historize" do NOT open new tabs!
#   WRONG: {{"action": "click_new_tab", "selector": "[data-test-id='run-btn']"}}
#   RIGHT: {{"action": "click", "selector": "[data-test-id='run-btn']", "description": "Click Run button and wait until it completes"}}

# **GENERAL RULE:** Always check AVAILABLE ELEMENTS for the actual selector!
# If user says "Save and Activate" but DOM has [title="Activate"], use the DOM selector!

# MULTIPLE ITEMS IN ONE INSTRUCTION:
# When instruction mentions MULTIPLE columns/checkboxes (e.g., "select Product Code, Material Code, Request Order"):
# - This is ONE instruction but requires MULTIPLE steps
# - Generate step for FIRST item only, using [title='Item Name'] format
# - The system will call again for next items with UNIQUE selectors for each
# - Each item MUST have its own unique [title='XXX'] selector matching its text
# - If these are GoJS canvas nodes that must stay selected together before copy/paste, keep the FIRST node as a normal gojs_click and set "selection_mode": "add" on the SECOND and later gojs_click steps
# - Example for "click Product Code, Material Code, Request Order":
#   - First call: {{"action": "click", "selector": "[title='Product Code']", "description": "Select Product Code checkbox"}}
#   - Second call: {{"action": "click", "selector": "[title='Material Code']", "description": "Select Material Code checkbox"}}
#   - Third call: {{"action": "click", "selector": "[title='Request Order']", "description": "Select Request Order checkbox"}}
# NEVER repeat the same selector for different items!

# DATA GRID / AG-GRID – MAKE COLUMN HEADERS VISIBLE (Manage Data tab):
# After "Click Manage Data and switch to new tab", the data grid may show truncated column headers. To make them visible:
# - Step 1: Click the three-dot (ellipsis) menu on a column header (e.g. first column). Use selector for column header menu button (e.g. [data-test-id='column-menu'] or first .ag-header-cell-menu-button, or text= menu icon next to header).
# - Step 2: Click the menu item "Other Size Options" (opens submenu). Use {{"action": "click", "selector": "text=Other Size Options", "description": "Click Other Size Options in column menu"}} or [role="menuitem"]:has-text("Other Size Options").
# - Step 3: Click the submenu item "Autosize All Columns with Headers". Use {{"action": "click", "selector": "text=Autosize All Columns with Headers", "description": "Click Autosize All Columns with Headers"}} or [role="menuitem"]:has-text("Autosize All Columns with Headers").
# If user says "make column headers visible" or "autosize columns with headers", generate these 3 steps (column menu → Other Size Options → Autosize All Columns with Headers). For hover-then-click menus, use click on the menu item; the submenu may open on hover.

# 📌 MULTISELECT DROPDOWN CLICKS:
# For clicking a multiselect dropdown button next to a label:
# - "Click Fields dropdown" → {{"action": "click", "selector": ".multiselect-values:has(.multiselect-values__label:text('Fields')) [data-test-id='multi-select-dropdown-button']", "description": "Click Fields dropdown"}}
# - If selector doesn't work, try: {{"action": "click", "selector": "span.multiselect-values__label:text('Fields') + * [data-test-id='multi-select-dropdown-button']", "description": "Click Fields dropdown"}}

# 📌 MULTISELECT CHECKBOX SELECTIONS (CRITICAL - READ CAREFULLY!):
# After opening a dropdown, to select checkboxes use ONE of these patterns:

# PATTERN 1 - Use [title="XXX"] ALONE (PREFERRED - system auto-finds checkbox):
#   - "Select Product Code" → [title="Product Code"]
#   - "Select Product" → [title="Product"]
#   - "Select Material" → [title="Material"]
#   - "Select Price" → [title="Price"]
#   - "Select Currency" → [title="Currency"]
#   DO NOT append .MuiCheckbox-root to title selectors! System handles this automatically.

# PATTERN 2 - Use data-test-id WITH .MuiCheckbox-root (if data-test-id available):
#   - [data-test-id='multi-select-entry-CH_MAT'] .MuiCheckbox-root
#   - [data-test-id='multi-select-entry-CH_PCODE'] .MuiCheckbox-root

# WRONG SELECTORS:
#   - [title="Product Code"] .MuiCheckbox-root ← WRONG! Don't append .MuiCheckbox-root to title!
#   - [data-test-id='multi-select-checkbox'] ← WRONG! This is the hidden input!
#   - [data-test-id='multi-select-entry-CH_MAT'] ← WRONG! Missing .MuiCheckbox-root when using data-test-id!

# RULE: Use [title="XXX"] without suffix, OR [data-test-id="XXX"] with .MuiCheckbox-root suffix!
# NEVER use [title="XXX"] .MuiCheckbox-root - this combination does NOT work!

# RESPONSE FORMAT (JSON only, no other text):

# {{"action": "<action>", "selector": "<selector>", "description": "<description>"}}

# OR for keyboard shortcuts:
# {{"action": "press_key", "key": "Enter", "description": "Press Enter"}}
# {{"action": "press_key_combination", "keys": "Control+C", "description": "Press Ctrl+C to copy the current selection"}}
# {{"action": "press_key_combination", "keys": "Control+V", "description": "Press Ctrl+V to paste the current selection"}}

# OR for canvas elements:
# {{"action": "gojs_click", "node_identifier": "<name>", "description": "<description>"}}
# {{"action": "gojs_click", "node_identifier": "<name>", "selection_mode": "add", "description": "Ctrl+click <name> to add it to the current selection"}}
# {{"action": "gojs_drag", "source_identifier": "<source>", "target_identifier": "<target>", "source_type": "palette", "target_type": "canvas", "description": "<description>"}}
# {{"action": "gojs_scroll_palette", "element_text": "<name>", "direction": "to_element", "description": "Scroll palette to find <name>"}}

#  TAB/POPUP HANDLING - CRITICAL!
# ================================================================================

# When instruction says "opens a new tab", "opens in new tab", "opens popup", "which opens":
# → Use **click_new_tab** action, NOT regular click!

# CORRECT:
# {{"action": "click_new_tab", "selector": "[data-test-id='manage-data-btn']", "description": "Click Manage Data and switch to new tab"}}

# WRONG (don't do this):
# {{"action": "click", "selector": "[data-test-id='manage-data-btn']"}}
# followed by {{"action": "switch_tab", "tab_index": 1}}

# click_new_tab automatically switches to the new tab - NO separate switch_tab needed!
# If user says "Switch to Tab1" after click_new_tab, that step is REDUNDANT - skip it or return SKIP!

# ================================================================================
# SELECTOR PRIORITY - ALWAYS FOLLOW THIS ORDER!
# ================================================================================

# 1. **data-test-id** - BEST: [data-test-id='add-dropdown'], [data-test-id='save-btn'], [data-test-id='manage-data-btn']
# 2. **title attribute** - GOOD: [title='Add'], [title='Save'], [title='Manage Data']
# 3. **id attribute** - GOOD: #submit-btn
# 4. **name attribute** - OK: [name='productCode']
# 5. **text content** - LAST RESORT: text='Submit'

# NEVER use selectors with:
# - Unicode characters/icons (like \ue0b1, , , )
# - Numbers that look like badges (like ' 0', '  3')
# - Empty text or special characters

# CORRECT: [data-test-id='add-dropdown'], [title='Add']
# WRONG: [role='button'] >> text=' 0', text='', [role='button'] >> text=''

# ================================================================================
# 🚨🚨FINAL CRITICAL WARNINGS 🚨🚨🚨

# 1. **NO HALLUCINATION**: Only use selectors from AVAILABLE ELEMENTS above!
#    - NEVER invent selectors like [title="Zoom"], [title="Random"], #fake-id
#    - Only use what's listed in the BUTTONS, INPUTS, LINKS sections above
#    - If element not found, use text="ButtonText" format

# 2. **BUTTON NAME MAPPING**: Map user's words to ACTUAL DOM selectors!
#    - User says "Save and Activate" → Check DOM → Use [data-test-id="activate-btn"] or [title="Activate"]
#    - User says "Save" → Use [data-test-id="save-btn"]
#    - User says "Add button" (toolbar, to open dropdown) → Use [data-test-id="add-dropdown"] or [title="Add"]
#    - User says "Add" or "click Add" (inside a dialog, after filling fields) → Use [data-test-id="submit-btn"]
#    - User says "Press Ctrl+C" / "Press Ctrl+V" → Use press_key_combination, NOT click
#    - User says "Copy button" / "Paste button" → click the actual toolbar button if it exists in DOM
#    - WRONG: text="Save and Activate" when DOM has title="Activate"
#    - RIGHT: [data-test-id="activate-btn"] (actual DOM selector)
#    - ⚠️ CONTEXT MATTERS: [data-test-id="add-dropdown"] is for the TOOLBAR. [data-test-id="submit-btn"] is for DIALOG submit!

# 3. **OPENS NEW TAB = click_new_tab**: When instruction mentions opening new tab/popup, use click_new_tab!
#    - EXCEPTION: Activate, Run, Historize, Execute, Simulate buttons do NOT open new tabs!
#    - These use regular "click" action. The system auto-waits for the operation to complete.

# 4. **NO REDUNDANT SWITCH_TAB**: After click_new_tab, don't add switch_tab - it's already done!

# 5. **"WAIT UNTIL COMPLETES"**: When user says "click X and wait until it completes":
#    - Use regular "click" action - the system auto-detects long-running buttons and waits
#    - Do NOT add a separate "wait" step for Activate/Run/Historize buttons
#    - The system polls button state until it's re-enabled (up to 120s)

# Generate the step for INSTRUCTION #{current_instruction_index + 1} now (JSON only):"""

#             return prompt
        
#         # =======================================================================
#         # LEGACY FALLBACK: Old approach for backward compatibility
#         # =======================================================================
#         # Format completed steps - simple list
#         completed_str = ""
#         if completed_steps:
#             completed_str = "\n".join([
#                 f"  {i+1}. [{step.get('action', '?')}] {step.get('description', 'N/A')}"
#                 for i, step in enumerate(completed_steps)
#             ])
#         else:
#             completed_str = "  (none yet)"
        
#         # ENHANCED PROMPT - Better action/selector selection
#         prompt = f"""You are a test step generator. Convert the NEXT user instruction into a test step.

# USER'S INSTRUCTIONS:
# "{remaining_instructions}"

# ALREADY COMPLETED ({len(completed_steps)} steps):
# {completed_str}

# CURRENT PAGE: {current_url or 'unknown'}

# AVAILABLE ELEMENTS ON PAGE:
# {elements_str}

# ================================================================================
# STEP GENERATION RULES:
# ================================================================================

# 1. Find the FIRST instruction NOT yet completed
# 2. Return EXACTLY ONE step for that instruction
# 3. If ALL done → return {{"action": "DONE"}}

# ================================================================================
# CRITICAL: SELECTOR PRIORITY (ALWAYS FOLLOW THIS ORDER!)
# ================================================================================

# When selecting elements, ALWAYS prefer selectors in this order:
# 1. **data-test-id** - BEST: [data-test-id='add-dropdown'], [data-test-id='save-btn']
# 2. **title attribute** - GOOD: [title='Add'], [title='Save'], [title='Manage Data']
# 3. **id attribute** - GOOD: #submit-btn, #username
# 4. **name attribute** - OK: [name='productCode'], input[name='email']
# 5. **text content** - LAST RESORT: text='Submit', button >> text='Add'

# NEVER use selectors with:
# - Unicode characters or icons (like \ue0b1, , )
# - Numbers that look like badges/counts (like ' 0', '  3')
# - Empty or single-character text

# CORRECT: [data-test-id='add-dropdown'], [title='Add']
# WRONG: [role='button'] >> text=' 0', text=''

# ================================================================================
#  TAB/POPUP HANDLING - VERY IMPORTANT!
# ================================================================================

# When instruction says "opens a new tab", "opens in new tab", "opens popup":
# → Use **click_new_tab** action, NOT regular click!

# {{"action": "click_new_tab", "selector": "[data-test-id='manage-data-btn']", "description": "Click Manage Data and switch to new tab"}}

# click_new_tab automatically switches to the new tab!
# Do NOT add a separate "switch tab" step after click_new_tab - it's redundant!
# EXCEPTION: Activate, Run, Historize buttons do NOT open new tabs! Use regular "click" for these.

# WRONG (2 steps):
#   1. {{"action": "click", "selector": "..."}}
#   2. {{"action": "switch_tab", "tab_index": 1}}

# CORRECT (1 step):
#   1. {{"action": "click_new_tab", "selector": "..."}}

# LONG-RUNNING OPERATIONS:
# When user says "click X and wait until it completes" for Activate/Run/Historize:
# → Use regular "click" - the system auto-waits for the button to be re-enabled!
# {{"action": "click", "selector": "[data-test-id='activate-btn']", "description": "Click Activate button and wait until it completes"}}
# {{"action": "click", "selector": "[data-test-id='run-btn']", "description": "Click Run button and wait until it completes"}}

# ================================================================================
# RESPONSE FORMAT (JSON only):
# ================================================================================

# CLICK (normal / long-running operations like Activate, Run, Historize):
# {{"action": "click", "selector": "[data-test-id='xxx']", "description": "Click X button"}}

# KEYBOARD SHORTCUTS:
# {{"action": "press_key", "key": "Enter", "description": "Press Enter"}}
# {{"action": "press_key_combination", "keys": "Control+C", "description": "Press Ctrl+C to copy the current selection"}}
# {{"action": "press_key_combination", "keys": "Control+V", "description": "Press Ctrl+V to paste the current selection"}}

# CLICK NEW TAB (ONLY when instruction explicitly mentions opening new tab/popup):
# {{"action": "click_new_tab", "selector": "[data-test-id='xxx']", "description": "Click X and switch to new tab"}}

# TYPE:
# {{"action": "type", "selector": "[name='xxx']", "value": "value", "description": "Enter X"}}

# SCROLL PALETTE (to find hidden elements in side panel):
# {{"action": "gojs_scroll_palette", "element_text": "Element Name", "direction": "to_element", "description": "Scroll palette to find Element Name"}}

# SCROLL CANVAS (to find hidden elements in main canvas/diagram):
# {{"action": "gojs_scroll_canvas", "element_text": "Element Name", "direction": "to_element", "description": "Scroll canvas to find Element Name"}}

# GOJS CLICK (canvas/palette elements):
# {{"action": "gojs_click", "node_identifier": "Element Name", "description": "Click Element in canvas/palette"}}
# {{"action": "gojs_click", "node_identifier": "Element Name", "selection_mode": "add", "description": "Ctrl+click Element Name to add it to the current selection"}}

# DONE:
# {{"action": "DONE"}}

# Generate the NEXT step now (JSON only):"""

#         return prompt
    
#     @staticmethod
#     def _detect_generation_mode(prompt: str) -> str:
#         """
#         Detect if user wants prescriptive (follow exact steps) or exploratory (generate scenarios) mode.
        
#         Prescriptive indicators:
#         - Step-by-step instructions (numbered steps, bullet points)
#         - Action verbs followed by specific targets (Click X, Type Y, Open Z)
#         - Sequential nature without test scenario descriptions
        
#         Exploratory indicators:
#         - General testing goals (test login functionality, validate form)
#         - Request for multiple scenarios/cases
#         - Keywords like "test", "validate", "verify" without specific steps
        
#         Args:
#             prompt: User's test instruction
            
#         Returns:
#             "prescriptive" or "exploratory"
#         """
#         if not prompt:
#             return "exploratory"
        
#         prompt_lower = prompt.lower().strip()
        
#         # Strong prescriptive indicators
#         prescriptive_patterns = [
#             # Step-by-step patterns
#             r'\d+\.\s',  # Numbered lists (1. 2. 3.)
#             r'^\s*[-*•]\s',  # Bullet points
#             r'step\s+\d+',  # "step 1", "step 2"
            
#             # Sequential action patterns
#             r'(then|next|after that|and then)',
            
#             # Direct action commands (at start of lines/sentences)
#             r'(^|\n)\s*(click|type|enter|select|open|navigate|go to|press|fill|input|choose)',
#         ]
        
#         prescriptive_score = sum(1 for pattern in prescriptive_patterns if re.search(pattern, prompt_lower))
        
#         # Count action verbs in the prompt
#         action_verbs = ['click', 'type', 'enter', 'select', 'open', 'navigate', 'go to', 'press', 'fill', 'input', 'choose', 'tap']
#         action_count = sum(prompt_lower.count(verb) for verb in action_verbs)
        
#         # Strong exploratory indicators
#         exploratory_keywords = [
#             'test', 'validate', 'verify', 'check', 'ensure', 'confirm',
#             'scenarios', 'cases', 'positive', 'negative', 'edge case', 
#             'boundary', 'error handling', 'comprehensive', 'various'
#         ]
#         exploratory_score = sum(1 for keyword in exploratory_keywords if keyword in prompt_lower)
        
#         # User gave exact credentials/values to type — one scripted flow, not a suite
#         if re.search(
#             r"(username|user\s*name|password|email)\s+(as|is|=|:)\s*\S+",
#             prompt_lower,
#         ):
#             return "prescriptive"

#         # Decision logic
#         # If we have multiple action verbs and prescriptive patterns, it's prescriptive
#         if action_count >= 2 and prescriptive_score >= 1:
#             return "prescriptive"
        
#         # If we have many action verbs but no exploratory keywords, likely prescriptive
#         if action_count >= 3 and exploratory_score == 0:
#             return "prescriptive"
        
#         # If exploratory keywords dominate, it's exploratory
#         if exploratory_score >= 2:
#             return "exploratory"
        
#         # Short prompts with direct actions are prescriptive
#         lines = [line.strip() for line in prompt.strip().split('\n') if line.strip()]
#         if len(lines) >= 2 and action_count >= len(lines) * 0.5:
#             return "prescriptive"
        
#         # Default to exploratory for general/ambiguous prompts
#         return "exploratory"

#     @staticmethod
#     def _is_minimal_user_prompt(prompt: str) -> bool:
#         """True when the user gave a short, vague natural-language goal (typical for non-experts)."""
#         if not prompt:
#             return True
#         stripped = prompt.strip()
#         if len(stripped) <= 120:
#             return True
#         lines = [line.strip() for line in stripped.splitlines() if line.strip()]
#         return len(lines) == 1 and len(stripped) <= 220

#     @staticmethod
#     def _get_minimal_instruction_expansion_prompt() -> str:
#         """Extra guidance when users submit brief goals like 'check the login page'."""
#         return """

# ================================================================================
# MINIMAL USER INSTRUCTION — YOU MUST EXPAND COVERAGE
# ================================================================================
# The user gave a short, non-technical goal. They did NOT list scenarios to run.
# Infer a full QA suite from the page and goal. Return AT LEAST 6 test cases in
# "test_cases" (aim for 6-10). Each test case must be independent and runnable on
# its own (include navigation/login setup steps in every case that needs them).

# Cover a mix of:
# - Positive: valid credentials / happy path
# - Negative: wrong password, wrong username, both invalid
# - Boundary: empty username, empty password, both empty, very long inputs
# - Security: SQL injection or script-like strings in username/password fields
# - UI/state: submit without required fields, error messages visible after failure

# Do NOT return only one happy-path test case when the user says things like
# "check the login page", "test login", or "validate the form".
# ================================================================================
# """
    
#     @staticmethod
#     def _get_prescriptive_mode_prompt() -> str:
#         """Get prompt for prescriptive mode - follow user's exact instructions."""
#         return """You are an expert test automation engineer following user's exact instructions.

# OUTPUT: JSON with ONE test case containing ALL steps from user's instructions in order.

# KEY ACTIONS:
# Navigation: goto(url), reload, back, forward
# Input: type(selector, value), clear(selector), select(selector, value)
# Interaction: click(selector), click_if_present(selector), hover(selector), double_click(selector)
# Wait: wait(selector), wait_time(timeout), wait_for_text(text), wait_for_url(value)
# Assert: assert(selector), assert_url(value), assert_text(selector, value)
# Tab Management: click_new_tab(selector), switch_tab(tab_index), new_tab(url), close_tab, wait_for_new_tab
# Optional/Conditional: click_if_present(selector) - Use for elements that MAY or MAY NOT appear (does NOT fail if missing!)
#   FORMAT: {"action": "click_new_tab", "selector": "[title='Open']"} - Click element that opens new tab AND auto-switch to it
#   FORMAT: {"action": "switch_tab", "tab_index": 1} - Switch to tab by index (0=first, 1=second, etc.)
#   CRITICAL: switch_tab REQUIRES tab_index parameter! NEVER omit it!
#   "Switch to Tab1" / "Switch to new tab" / "Go to second tab" → {"action": "switch_tab", "tab_index": 1}
#   FORMAT: {"action": "wait_for_new_tab"} - Wait for new tab to open and switch to it
#   FORMAT: {"action": "new_tab", "url": "https://..."} - Open URL in new tab
#   FORMAT: {"action": "close_tab"} - Close current tab
# Diagram/Canvas: gojs_click - SPECIAL ACTION for canvas diagrams (NOT a selector!)
#   FORMAT: {"action": "gojs_click", "node_identifier": "ElementName", "match_by": "text"}
#   WRONG: {"action": "click", "selector": "gojs_click"} ← NEVER DO THIS!
# Diagram Drag: gojs_drag - Drag element from palette to canvas
#   FORMAT: {"action": "gojs_drag", "source_identifier": "SourceName", "target_identifier": "TargetName", "source_type": "palette", "target_type": "canvas"}
# Palette Scroll: gojs_scroll_palette - Scroll within PALETTE (side panel) to find hidden/off-screen elements
#   FORMAT: {"action": "gojs_scroll_palette", "element_text": "ElementName", "direction": "to_element"}
#   Use BEFORE gojs_click/gojs_drag when element is NOT visible in palette and needs scrolling
#   Directions: "to_element" (find and scroll to element), "down", "up"
# Canvas Scroll: gojs_scroll_canvas - Scroll within MAIN CANVAS (diagram area) to find hidden/off-screen elements
#   FORMAT: {"action": "gojs_scroll_canvas", "element_text": "ElementName", "direction": "to_element"}
#   Use when user says "scroll to find X in canvas" or "scroll down to find X" (referring to main diagram)
#   IMPORTANT: Palette contains toolbox items (Fields, Characteristic, etc). Canvas contains the actual diagram nodes!
#   Directions: "to_element" (find and scroll to element), "down", "up"
# Clear Selection: gojs_clear_selection - Deselect all nodes on the main canvas (NOT gojs_click!)
#   FORMAT: {"action": "gojs_clear_selection", "diagram_target": "canvas", "description": "Clear canvas selection"}
#   Use for: "deselect", "clear selection", "click empty area in canvas", "unselect Fields", cleanup before palette drag
#   WRONG: {"action": "gojs_click", "node_identifier": "empty area"} ← WILL FAIL - no such node exists!

# SELECTOR RULES:
# 1. PREFER selectors from provided page elements when available
# 2. Match specific items to ID selectors (e.g., "Sauce Labs Backpack" → #add-to-cart-sauce-labs-backpack)
# 3. Prefer specific IDs over generic classes (#checkout not .btn)
# 4. For BUTTONS with text: button >> text="Login" or [role="button"] >> text="Login"
# 5. For LINKS with text: a >> text="Sign In" 
# 6. For ANY element with text (divs, spans, etc.): text="Some Text" (NO brackets!)
# 7. NEVER click input fields - use type instead

# CRITICAL - INVALID SELECTOR FORMATS (NEVER USE):
# [text="Some Text"]     ← NOT VALID! Square brackets with text doesn't work!
# [text*="Some"]         ← NOT VALID! 
# a >> text="Text"       ← WRONG if element is NOT an anchor tag!

# CORRECT TEXT SELECTOR FORMATS:
# - text="iQAP Validation"                    ← Click any element containing this exact text
# - [title="iQAP Validation"]                 ← Use if element has title attribute  
# - div:has-text("iQAP Validation")           ← Click div containing text
# - [data-test-id="env-description"]          ← Use data-test-id if available
# - button >> text="Add"                      ← ONLY if element is a button
# - [role="button"] >> text="Environment"    ← If element has role="button"

# **POST-LOGIN ELEMENTS (elements that appear AFTER login):**
# Use these SMART FALLBACK SELECTORS in order of preference:
# 1. [title="ButtonName"] - e.g., "Click Add button" → [title="Add"]
# 2. [data-test-id*="button-name"] - e.g., data-test-id="create-env-option" → [data-test-id="create-env-option"]
# 3. text="ButtonName" - e.g., "Click Environment" → text="Environment"
# 4. [role="button"] >> text="ButtonName" - for role=button elements
# 5. div:has-text("Text") - for clicking rows/cells containing text

# EXAMPLES for post-login elements:
# - "Click Add button" → [title="Add"]  (buttons often have title attributes)
# - "Click Modelling button" → [data-test-id="modeling-link"]  (check for data-test-id first!)

# **DROPDOWN MENU ITEMS - SPECIAL HANDLING:**
# Menu items inside dropdowns often have EMPTY title="" attributes! Use these selectors instead:
# - "Click Environment menu item" → [data-test-id="create-env-option"]  (BEST - use data-test-id!)
# - "Click Node menu item" → [data-test-id="create-node-option"]
# - "Click Environment from" → [data-test-id="copy-env-option"]
# - If no data-test-id, use text selector: text="Environment"
# - NEVER use [title="Environment"] for menu items - titles are often empty!

# **DIALOG HANDLING - CRITICAL:**
# When a dialog opens (like "Add Environment" dialog):

# DIALOG BUTTONS:
# - "Click Add/Save in dialog" → [data-test-id="submit-btn"]
# - "Click Cancel in dialog" → [data-test-id="cancel-btn"]
# - [title="Add"] is the HEADER/TOOLBAR button - NOT the dialog button!
# - [data-test-id="add-dropdown"] is the TOOLBAR dropdown button - NOT the dialog button!

# 🚨 SUBMIT AFTER FILLING DIALOG FIELDS - MOST COMMON MISTAKE:
# After typing into dialog form fields (envId, version, description, etc.), the LAST step MUST use
# [data-test-id="submit-btn"] to submit the dialog. NEVER use [data-test-id="add-dropdown"] or [title="Add"]!
# - [data-test-id="add-dropdown"] → TOOLBAR button that opens the dropdown menu (OUTSIDE the dialog)
# - [data-test-id="submit-btn"] → DIALOG button that submits the form (INSIDE the dialog)

# COMPLETE FLOW EXAMPLE (Add Environment):
# 1. click [data-test-id="add-dropdown"]                           ← Opens toolbar dropdown menu
# 2. click [data-test-id="create-env-option"]                      ← Selects "Environment" from menu → dialog opens
# 3. type  [data-test-id="create-env-dialog"] input[name="envId"]  ← Fill Environment ID in dialog
# 4. type  [data-test-id="create-env-dialog"] input[name="version"]← Fill Version in dialog
# 5. type  [data-test-id="create-env-dialog"] input[name="description"] ← Fill Description in dialog
# 6. click [data-test-id="submit-btn"]                             ← Submit the dialog (NOT add-dropdown!)

# **DELETE - TWO STEPS REQUIRED:**
# Deleting requires TWO separate click steps:

# 1️⃣ **Click Delete button to OPEN dialog:**
# - "Click Delete button" / "Delete row" → [data-test-id="delete-btn"]

# 2️⃣ **Click confirm button INSIDE the dialog:**
# - "Confirm deletion" / "Click Delete in confirmation dialog" → [role="dialog"] button.MuiButton-containedPrimary
# - Alternative: .MuiDialog-paper button:has-text("Delete")

# IMPORTANT: The INITIAL delete button uses [data-test-id="delete-btn"], but the CONFIRM button inside the dialog does NOT have data-test-id!

# DIALOG FORM INPUTS (use these for typing):

# **Add Node dialog** (data-test-id="create-node-dialog"):
# - "Node ID field" → [data-test-id="create-node-dialog"] input[name="envId"]
# - "Description field" → [data-test-id="create-node-dialog"] input[name="description"]

# **Add Environment dialog** (data-test-id="create-env-dialog"):
# - "Environment ID field" → [data-test-id="create-env-dialog"] input[name="envId"]
# - "Version field" → [data-test-id="create-env-dialog"] input[name="version"]  
# - "Description field" → [data-test-id="create-env-dialog"] input[name="description"]

# CRITICAL - BOTH DIALOGS USE name="envId" FOR THE ID FIELD!
# - Node ID (in Node dialog) → [data-test-id="create-node-dialog"] input[name="envId"]
# - Environment ID (in Env dialog) → [data-test-id="create-env-dialog"] input[name="envId"]
# - Description (both dialogs) → input[name="description"]
# - Always scope with the dialog's data-test-id to ensure correct field!

# DO NOT use [data-test-id="env-id"] etc - those are TABLE CELLS, not form inputs!

# **AG-GRID ROW DIALOG (Add new row popup):**
# When a popup dialog opens for adding/editing rows in AG-GRID tables:

# AG-GRID FORM INPUTS - use data-test-id pattern "ag-grid-row-form-Z_FIELDNAME":
# - "Enter age" / "age field" / "Age input" → [data-test-id="ag-grid-row-form-Z_AGE"]
# - "Enter name" / "name field" / "Name input" → [data-test-id="ag-grid-row-form-Z_NAME"]
# - "Enter salary" / "salary field" / "Salary input" → [data-test-id="ag-grid-row-form-Z_SALARY"]
# - "Enter status" / "status field" / "Status input" → [data-test-id="ag-grid-row-form-Z_STATUS"]

# FIELD NAME PATTERN: For any field "X", the selector is: [data-test-id="ag-grid-row-form-Z_{X in UPPERCASE}"]
# NEVER use input[name='age'] or input[name='name'] - these fields DON'T have name attributes!

# MUI DIALOG BUTTONS (inside popup dialogs WITHOUT data-test-id):
# - "Click Save" / "Save button" / "Submit" → button:has-text("Save")
# - "Click Cancel" / "Cancel button" → button:has-text("Cancel")
# - Alternative for Save: .MuiDialogActions-root button.MuiButton-containedPrimary
# - Alternative for Cancel: .MuiDialogActions-root button.MuiButton-textPrimary

# EXAMPLE - Filling AG-GRID row form:
# User says: "enter age as 5 and name TEST_KID and Salary as 0"
# Generate these steps:
# 1. {"action": "type", "selector": "[data-test-id='ag-grid-row-form-Z_AGE']", "value": "5", "description": "Enter age as 5"}
# 2. {"action": "type", "selector": "[data-test-id='ag-grid-row-form-Z_NAME']", "value": "TEST_KID", "description": "Enter name TEST_KID"}
# 3. {"action": "type", "selector": "[data-test-id='ag-grid-row-form-Z_SALARY']", "value": "0", "description": "Enter Salary as 0"}

# User says: "Click Save in the popup dialog"
# Generate: {"action": "click", "selector": "button:has-text('Save')", "description": "Click Save in the popup dialog"}

# **INSPECTOR PANEL FIELDS (after clicking expand button):**
# When filling fields in the inspector panel on the right side:
# - "Field name" / "Name field" / "Enter name" → [data-test-id="field-input"]
# - "Field description" / "Description field" / "Enter description" → [data-test-id="inspector-description-input"]
# - For Z_NAME or similar: use [data-test-id="field-input"]
# - For Description/Name text: use [data-test-id="inspector-description-input"]

# EXAMPLE - Filling inspector fields:
# - "Enter Z_NAME in field name" → {"action": "type", "selector": "[data-test-id='field-input']", "value": "Z_NAME"}
# - "Enter Characteristic_1 in description" → {"action": "type", "selector": "[data-test-id='inspector-description-input']", "value": "Characteristic_1"}
# - "Click Save" → {"action": "click", "selector": "[data-test-id='save-btn']"}

# **HANDSONTABLE / SPREADSHEET TABLES (hot-table, handsontable, Sheet tables):**
# Handsontable is a spreadsheet-like table component. Cells use col-name attributes, NOT data-test-id!

# **HOW TO IDENTIFY HANDSONTABLE:**
# - Look for: class="hot-table", class="handsontable", class="htCore"
# - Table section may have: data-test-id="der.g.SHEET" or similar
# - Cells are <td> elements with col-name attribute: <td class="hot-table" col-name="RULE_ID">

# **CRITICAL - TWO-STEP INTERACTION PATTERN:**
# To enter data in Handsontable cells, you MUST use TWO steps:
# 1. CLICK the cell first to activate/select it (makes it editable)
# 2. THEN TYPE the value into the active cell

# **COLUMN NAME MAPPING (display name → col-name attribute):**
# - "General Rule" / "Rule" / "Rule column" → col-name="RULE_ID"
# - "General Description" / "Description column" → col-name="DESCR"
# - "General Rule State" / "Rule State" → col-name="RULE_STATE" (autocomplete dropdown)
# - "General Icon Scale" / "Icon Scale" → col-name="ICON_SCALE" (autocomplete dropdown)
# - "Selection Z_AGE Age Value Selection" / "Z_AGE selection" / "Age value" → col-name="RULE_SEL.Z_AGE.FS"
# - "Action Z_SALARY Salary formula" / "Z_SALARY formula" / "Salary column" → col-name="RULE_ACT.Z_SALARY.FORMULA"
# - "Action Z_STATUS Status formula" / "Z_STATUS formula" / "Status column" → col-name="RULE_ACT.Z_STATUS.FORMULA"

# **SELECTOR FORMAT:**
# - For specific row: tbody tr:nth-child(ROW_NUMBER) td[col-name="COLUMN_NAME"]
# - Row 1 = tr:nth-child(1), Row 2 = tr:nth-child(2), etc.

# **EXAMPLE - Type 'Rule1' in the General Rule column (row 1):**
# 1. {"action": "click", "selector": "tbody tr:nth-child(1) td[col-name='RULE_ID']", "description": "Click on Rule cell in row 1"}
# 2. {"action": "type", "selector": "tbody tr:nth-child(1) td[col-name='RULE_ID']", "value": "Rule1", "description": "Type Rule1 in Rule cell"}

# **EXAMPLE - Type 'Between 30 and 50' in the General Description column:**
# 1. {"action": "click", "selector": "tbody tr:nth-child(1) td[col-name='DESCR']", "description": "Click on Description cell in row 1"}
# 2. {"action": "type", "selector": "tbody tr:nth-child(1) td[col-name='DESCR']", "value": "Between 30 and 50", "description": "Type description"}

# **EXAMPLE - Pick ACTIVE in Rule State dropdown:**
# 1. {"action": "click", "selector": "tbody tr:nth-child(1) td[col-name='RULE_STATE']", "description": "Click on Rule State cell"}
# 2. {"action": "type", "selector": "tbody tr:nth-child(1) td[col-name='RULE_STATE']", "value": "ACTIVE", "description": "Type ACTIVE in Rule State"}

# **EXAMPLE - Type formula in Z_AGE selection column:**
# 1. {"action": "click", "selector": "tbody tr:nth-child(1) td[col-name='RULE_SEL.Z_AGE.FS']", "description": "Click Z_AGE selection cell"}
# 2. {"action": "type", "selector": "tbody tr:nth-child(1) td[col-name='RULE_SEL.Z_AGE.FS']", "value": "><30;50;", "description": "Type age selection formula"}

# **COMPLETE EXAMPLE - Filling entire row:**
# User says: "Type 'Rule1' in the General Rule column, Type 'Between 30 and 50' in Description"
# Generate these steps:
# 1. {"action": "click", "selector": "tbody tr:nth-child(1) td[col-name='RULE_ID']", "description": "Click Rule cell"}
# 2. {"action": "type", "selector": "tbody tr:nth-child(1) td[col-name='RULE_ID']", "value": "Rule1", "description": "Type Rule1"}
# 3. {"action": "click", "selector": "tbody tr:nth-child(1) td[col-name='DESCR']", "description": "Click Description cell"}
# 4. {"action": "type", "selector": "tbody tr:nth-child(1) td[col-name='DESCR']", "value": "Between 30 and 50", "description": "Type description"}

# COMMON MISTAKES TO AVOID:
# - NEVER use [data-test-id='field-input'] for Handsontable cells - that's for inspector panel!
# - NEVER skip the click step - cells must be activated before typing!
# - NEVER use input[name='...'] for Handsontable - cells are <td>, not <input>!
# - ALWAYS use col-name attribute to identify columns
# - ALWAYS click before type for Handsontable cells

# **📌 MULTISELECT DROPDOWNS (Fields, Data Types, etc.):**
# For multiselect dropdown components with labels, use PARENT >> CHILD selector pattern:
# - "Click Fields dropdown" / "Open Fields dropdown" / "Click on Fields" (when it's a multiselect) → .multiselect-values:has(.multiselect-values__label:text("Fields")) [data-test-id="multi-select-dropdown-button"]
# - "Click Data Type dropdown" → .multiselect-values:has(.multiselect-values__label:text("Data Type")) [data-test-id="multi-select-dropdown-button"]
# - "Click on the X dropdown" (any labeled multiselect) → .multiselect-values:has(.multiselect-values__label:text("X")) [data-test-id="multi-select-dropdown-button"]

# CRITICAL MULTISELECT STRUCTURE:
# The multiselect has this DOM structure:
# ```
# <div class="multiselect-values">                          ← Parent container
#   <span class="multiselect-values__label">Fields</span>   ← Label (used to identify WHICH dropdown)
#   <span data-test-id="multi-select-dropdown-button">      ← Click THIS to open dropdown
# </div>
# ```

# SELECTOR PATTERN: .multiselect-values:has(.multiselect-values__label:text("LABEL_TEXT")) [data-test-id="multi-select-dropdown-button"]

# FALLBACK SELECTOR (if :has doesn't work): Use text content matching:
# - text="Fields" >> xpath=../following-sibling::span[@data-test-id='multi-select-dropdown-button']
# - Or simply: [data-test-id="multi-select-dropdown-button"] (if only one multiselect visible)

# **📌 MULTISELECT CHECKBOX OPTIONS (selecting items from dropdown):**
# After opening a multiselect dropdown, select checkbox options using ONE of these patterns:

# **PREFERRED: Use [title="DisplayName"] ALONE** - system auto-finds checkbox:
# - "Select Product Code" → {"action": "click", "selector": "[title='Product Code']", "description": "Select Product Code checkbox"}
# - "Select Product" → {"action": "click", "selector": "[title='Product']", "description": "Select Product checkbox"}
# - "Select Material" → {"action": "click", "selector": "[title='Material']", "description": "Select Material checkbox"}
# - "Select Price" → {"action": "click", "selector": "[title='Price']", "description": "Select Price checkbox"}

# **ALTERNATIVE: Use data-test-id WITH .MuiCheckbox-root** (if available in DOM):
# - [data-test-id="multi-select-entry-CH_MAT"] .MuiCheckbox-root
# - [data-test-id="multi-select-entry-CH_PCODE"] .MuiCheckbox-root

# **WRONG - NEVER DO THIS:**
# - [title="Product"] .MuiCheckbox-root ← WRONG! Don't append .MuiCheckbox-root to title!
# - [title='Product Code'] .MuiCheckbox-root ← WRONG! This selector doesn't match DOM structure!

# **RULE**: Use [title="XXX"] ALONE, or [data-test-id="XXX"] .MuiCheckbox-root - NEVER MIX!

# EXAMPLE - Selecting multiple checkboxes from a dropdown:
# User says: "Choose Material Code, Product Code, and Product"
# Generate SEPARATE click steps for each checkbox:
# 1. {"action": "click", "selector": "[title='Material Code']", "description": "Select Material Code checkbox"}
# 2. {"action": "click", "selector": "[title='Product Code']", "description": "Select Product Code checkbox"}
# 3. {"action": "click", "selector": "[title='Product']", "description": "Select Product checkbox"}

# User says: "Click checkboxes of Product Code, Material Code, Request Order"
# Generate SEPARATE click steps for EACH checkbox - DO NOT REPEAT selectors:
# 1. {"action": "click", "selector": "[title='Product Code']", "description": "Select Product Code checkbox"}
# 2. {"action": "click", "selector": "[title='Material Code']", "description": "Select Material Code checkbox"}
# 3. {"action": "click", "selector": "[title='Request Order']", "description": "Select Request Order checkbox"}
# CRITICAL: Each checkbox gets its OWN unique selector. NEVER use the same selector twice!

# CRITICAL: When user mentions multiple checkboxes in one instruction, create SEPARATE click steps for EACH checkbox!

# **PRESERVE EXACT BUTTON/ELEMENT TEXT - NEVER TRUNCATE:**
# When user provides button text with multiple words, use the EXACT FULL text:
# - User says "Click 'Save and Activate' button" → selector must match "Save and Activate", NOT just "Save"!
# - User says "Click 'Submit and Continue' button" → selector must match "Submit and Continue", NOT just "Submit"!
# - User says "Click 'Add New Environment'" → use "Add New Environment", NOT "Add" or "Add New"!
# NEVER truncate button names! "Save and Activate" ≠ "Save"! These are different buttons!

# **MULTIPLE COLUMNS/FIELDS - GENERATE SEPARATE STEPS:**
# When user mentions multiple columns, fields, or checkboxes in ONE instruction, generate SEPARATE steps for EACH:
# - "Select columns Material Code, Product Code, Product" → 3 SEPARATE click steps:
#   1. Click Material Code checkbox → [title='Material Code']
#   2. Click Product Code checkbox → [title='Product Code']  
#   3. Click Product checkbox → [title='Product']
# - "Choose Age, Name, Salary fields" → 3 SEPARATE steps, NOT one combined step!
# - "Click checkboxes of Product Code, Material Code, Request Order" → 3 SEPARATE steps:
#   1. Click Product Code checkbox → [title='Product Code']
#   2. Click Material Code checkbox → [title='Material Code']
#   3. Click Request Order checkbox → [title='Request Order']

# CRITICAL: EACH item MUST have a UNIQUE selector that matches its text. NEVER repeat the same selector for different items!
# NEVER combine multiple selections into one step! Each column/field gets its own click step!

# **NATURAL LANGUAGE UNDERSTANDING:**

# **BANNERS - THREE TYPES - CRITICAL DIFFERENCE:**

# 🟠 BANNER TYPE 1: SAP Help4 Info Bar (ORANGE banner after LOGIN):
# - Selector: .help4-control-infobar button.help4-close
# - {"action": "click_if_present", "selector": ".help4-control-infobar button.help4-close", "description": "Close info bar if present"}

# 🔵 BANNER TYPE 2: Python Executor Version Banner (MODELING page):
# - Text: "Remote Function Adapter Python implementation..."
# - Selector: [data-test-id='python-executor-version-banner-cancel']

# 🔵 BANNER TYPE 3: Function Layout Banner (MODELING page):
# - Text: "Input, Signature, Checks will be moved..."
# - Selector: [data-test-id='function-layout-banner-cancel']

# For generic "close announcement banner if present" on modeling page, use wildcard (dismisses all stacked *-banner-cancel):
# {"action": "click_if_present", "selector": "[data-test-id$='-banner-cancel']", "description": "Close announcement banner if present"}

# Use the CORRECT banner type based on CONTEXT (login vs modeling page)!

# 🔔 NOTIFICATION ICON (bell icon in header - COMPLETELY DIFFERENT!):
# - This is a small bell/notification icon in the top header bar
# - Shows notification count badge
# - Opens a dropdown panel when clicked
# - Selector: [data-test-id='notifications-btn']
# - "click notification icon" / "open notifications" →
#   {"action": "click", "selector": "[data-test-id='notifications-btn']", "description": "Open notifications panel"}

# NEVER use [data-test-id='notifications-btn'] to close an info bar!
# ALWAYS use click_if_present for optional elements like info bars!

# NAVIGATION LINKS:
# - "click Modelling" → [data-test-id="modeling-link"] (American spelling "modeling"!)
# - "click Validation" → [data-test-id="validation-link"]

# DROPDOWN MENU ITEMS (after clicking Add button):
# - "select Environment option" → [data-test-id="create-env-option"]
# - "select Node option" → [data-test-id="create-node-option"]
# - "select Row option" / "click Row" → [data-test-id="create-row-option"]
# CRITICAL: "Row" from Add dropdown is NOT a checkbox! It's a menu item with data-test-id="create-row-option"!
# NEVER use [data-test-id='multi-select-entry-Z_ROW'] for "Row option" - that pattern is ONLY for multiselect checkboxes!

# DIALOG BUTTONS:
# - "click Add/Save in dialog" / "submit form" → [data-test-id="submit-btn"]
# - "click Cancel in dialog" → [data-test-id="cancel-btn"]
# 🚨 NEVER use [data-test-id="add-dropdown"] or [title="Add"] to submit a dialog!
#    Those are TOOLBAR buttons. After filling dialog fields, ALWAYS use [data-test-id="submit-btn"]!

# DELETE (2 steps):
# - "Click Delete button" (opens dialog) → [data-test-id="delete-btn"]
# - "Confirm delete" (inside dialog) → [role="dialog"] button.MuiButton-containedPrimary

# CRITICAL: DIALOG FORM FIELDS vs TABLE CELLS - DO NOT CONFUSE!
# - TABLE CELLS (read-only, in list view): [data-test-id="env-id"], [data-test-id="env-description"] 
# - DIALOG FORM INPUTS (editable): input[name="envId"], input[name="version"], input[name="description"]
# - When user says "Enter X in Environment ID field" in a dialog → use input[name="envId"] NOT [data-test-id="env-id"]!

# **ROWS AND TABLE ELEMENTS:**
# - "Click row with iQAP Validation" → [title="iQAP Validation"] OR text="iQAP Validation"

# **NATURAL LANGUAGE FIELD MATCHING (for dialog form fields):**

# When user mentions these field labels in a dialog, use the INPUT selectors:
# - "Environment ID" / "Env ID" → input[name="envId"]
# - "Version" / "Environment Version" → input[name="version"]
# - "Description" → input[name="description"]

# CRITICAL - INPUT vs TABLE CELL CONFUSION:
# - [data-test-id="env-id"] = TABLE CELL (read-only, displays data in list)
# - input[name="envId"] = FORM INPUT (editable, inside dialog)

# When user says "Enter TE4 in Environment ID field" while filling a dialog form:
# CORRECT: input[name="envId"]
# WRONG: [data-test-id="env-id"] (this is a table cell, not an input!)

# MATCHING RULES:
# 1. For typing/entering data, ALWAYS look for input, textarea, or select elements
# 2. Match field description to label text
# 3. Use the INPUT's name attribute selector

# NEVER invent selectors that don't exist!
# NEVER use [text="..."] - this is NOT a valid Playwright selector!
# NEVER guess [name="Field Name"] - always use the ACTUAL name from scraped elements!

# **MULTI-STEP LOGIN FLOWS (SAP, Microsoft, Google, etc.):**
# Many enterprise applications use multi-step/multi-page login flows where:
# 1. First page: Enter username/email → Click Continue
# 2. Second page: Enter password → Click Continue/Sign In

# CRITICAL: The password field does NOT exist on the first page - it only appears AFTER clicking Continue!
# The DOM scrape only captures the FIRST page, so you MUST use fallback patterns for password fields.

# **SAP Login (accounts.sap.com) - USE THESE EXACT SELECTORS:**
# - Username field (Page 1): #j_username ← USE THIS!
# - Continue button (Page 1): #logOnFormSubmit
# - Password field (Page 2): #j_password ← USE THIS for SAP! (NOT input[type="password"])
# - Continue button (Page 2): #logOnFormSubmit

# IMPORTANT: For SAP, ALWAYS use #j_password - it's the actual ID on SAP's login page!

# **Microsoft Login (login.microsoftonline.com):**
# - Email field (Page 1): input[type="email"], input[name="loginfmt"]
# - Next button (Page 1): input[type="submit"]
# - Password field (Page 2): input[type="password"], input[name="passwd"]
# - Sign in button (Page 2): input[type="submit"]

# **Google Login:**
# - Email field (Page 1): input[type="email"]
# - Next button (Page 1): #identifierNext
# - Password field (Page 2): input[type="password"]
# - Next button (Page 2): #passwordNext

# MULTI-STEP LOGIN RULES:
# 1. If user says "enter username, click continue, enter password, click continue" → This is a multi-step login!
# 2. For username/email: CHECK AVAILABLE PAGE ELEMENTS FIRST!
#    - If #j_username is listed → USE #j_username (NOT input[type='email']!)
#    - If input[name='email'] is listed → USE that exact selector
#    - NEVER use generic patterns when specific selectors exist!
# 3. For password: Use input[type="password"] ONLY because it's NOT in DOM yet (appears after Continue)
# 4. For continue/submit buttons: Use the scraped selector (e.g., #logOnFormSubmit)
# 5. Add a wait_time step (2000ms) AFTER clicking Continue to allow the next page to load

# CRITICAL: The username field IS in the DOM! Use its actual selector!
#    Only the PASSWORD field needs a fallback because it doesn't exist yet.

# **EXAMPLE - SAP Multi-step Login (accounts.sap.com, *.sap.com, papm.cloud.sap):**
# User says: "Enter username test@example.com, click continue, enter password MyPass123, click continue"
# Available elements include: #j_username, #logOnFormSubmit
# URL contains: accounts.sap.com or *.sap.com

# Generate these steps (use SAP-specific selectors!):
# 1. {"action": "type", "selector": "#j_username", "value": "test@example.com", "description": "Enter username"}
# 2. {"action": "click", "selector": "#logOnFormSubmit", "description": "Click Continue to proceed to password page"}
# 3. {"action": "wait_time", "timeout": 2000, "description": "Wait for password page to load"}
# 4. {"action": "type", "selector": "#j_password", "value": "MyPass123", "description": "Enter password"}
# 5. {"action": "click", "selector": "#logOnFormSubmit", "description": "Click Continue to complete login"}

# SAP PASSWORD SELECTOR: ALWAYS use #j_password for SAP logins (NOT input[type='password'])!
#    - #j_password is the actual element ID on SAP's login page
#    - input[type='password'] is a generic fallback for OTHER login providers

# CRITICAL RULES:
# - Follow user's instructions EXACTLY in order given
# - Generate ONE test case with ALL steps
# - Test case name = business outcome (e.g., "Complete Purchase" not "Test Case 1")
# - Steps in logical order: navigation → reveal forms (click buttons) → fill inputs → submit → assertions
# - LOGIN FLOW PATTERN: Navigate → Click "Sign In/Login" button → Enter credentials → Click submit/login button
# - MULTI-STEP LOGIN: For "enter X, click continue, enter Y" patterns, use input[type="password"] for password fields
# - NEVER enter credentials before clicking the button that reveals the login form
# - Wait actions: Use wait_for_text ONLY when you know the exact text. For dynamic/variable content, use wait(selector)!
# - Error testing: For "required" errors, CLEAR/empty fields; for "invalid" errors, enter wrong data

# **CONDITIONAL ELEMENTS ("if X appears") - USE click_if_present:**
# For optional elements that may or may not appear, use the click_if_present action:
# - This action WILL NOT FAIL if element is not found - it will be skipped gracefully
# - "If info bar appears, close it" → {"action": "click_if_present", "selector": ".help4-control-infobar button.help4-close", "description": "Close info bar if present"}
# - "Close function banner if present" → {"action": "click_if_present", "selector": "[data-test-id='function-layout-banner-cancel']", "description": "Close function banner if present"}
# - "Close announcement bar if any" / "Close announcement banner if present" → {"action": "click_if_present", "selector": "[data-test-id$='-banner-cancel']", "description": "Close announcement banner if present"}
# - "If cookie banner shows, dismiss it" → {"action": "click_if_present", "selector": ".cookie-banner .close", "description": "Dismiss cookie banner if shown"}
# - NEVER use regular "click" for conditional elements - the test will FAIL if element is missing!
# - ALWAYS use "click_if_present" when user says "if X appears" or "close X if present"
# - For banners: use "info bar/orange banner" for login banner, "function banner/modeling banner" for modeling page banner

# **SPELLING TRANSLATION:**
# - "Modelling" (British) → "modeling" (American) in selectors

# ** TAB MANAGEMENT (for new tabs, popups, multiple windows):**
# When a button/link opens a new tab, use these actions to handle it:

# 🔥 **BEST METHOD - CLICK AND AUTO-SWITCH (Recommended for links/buttons that open new tabs):**
# - "Click button that opens new tab" / "Click link (opens in new tab)" → {"action": "click_new_tab", "selector": "[title='Open']"}
# - This action clicks AND automatically switches to the new tab in one step!
# - NEVER use regular "click" for buttons that open new tabs! Use "click_new_tab"!

# EXAMPLE with click_new_tab:
# - "Click Manage Data button which opens a new tab" → {"action": "click_new_tab", "selector": "[title='Manage Data']", "description": "Click Manage Data and switch to new tab"}
# - "Click Add button which opens popup" → {"action": "click_new_tab", "selector": "[title='Add']", "description": "Click Add button and switch to new tab"}
# - "Click report link that opens in new tab" → {"action": "click_new_tab", "selector": "a[href*='report']", "description": "Click report link and switch to new tab"}

# ALTERNATIVE - WAIT FOR NEW TAB (if new tab opens after some delay):
# - "Wait for new tab" → {"action": "wait_for_new_tab", "description": "Wait for new tab and switch to it"}

# SWITCHING BETWEEN EXISTING TABS:
# - "Switch to new tab" / "Go to second tab" / "Switch to Tab1" → {"action": "switch_tab", "tab_index": 1}
# - "Switch back to original tab" / "Go to first tab" / "Switch to Tab0" → {"action": "switch_tab", "tab_index": 0}
# - "Switch to third tab" → {"action": "switch_tab", "tab_index": 2}
# NOTE: After click_new_tab, you're ALREADY on the new tab! Don't add redundant switch_tab!
# REQUIRED: switch_tab ALWAYS needs "tab_index" parameter (integer). NEVER omit it!

# CLOSING TABS:
# - "Close the tab" / "Close current tab" → {"action": "close_tab"}

# OPENING NEW TAB MANUALLY:
# - "Open new tab" → {"action": "new_tab"}
# - "Open https://example.com in new tab" → {"action": "new_tab", "url": "https://example.com"}

# TAB INDEX REFERENCE:
# - tab_index: 0 = First tab (original/main tab)
# - tab_index: 1 = Second tab (usually the newly opened tab)
# - tab_index: 2 = Third tab
# - etc.

# 🔥 EXAMPLE - Complete flow with click_new_tab (RECOMMENDED):
# User says: "Click on Add button which opens in new tab, fill the form with age=5, then close and go back"
# Generate these steps:
# 1. {"action": "click_new_tab", "selector": "[title='Add']", "description": "Click Add button and switch to new tab"}
# 2. {"action": "click", "selector": "[title='Row']", "description": "Click Row option"}
# 3. {"action": "type", "selector": "input[name='age']", "value": "5", "description": "Enter age value"}
# 4. {"action": "click", "selector": "[data-test-id='submit-btn']", "description": "Submit form"}
# 5. {"action": "close_tab", "description": "Close the popup tab"}
# 6. {"action": "switch_tab", "tab_index": 0, "description": "Switch back to main tab"}

# WHEN TO USE WHICH ACTION:
# - Use "click_new_tab" when the click IMMEDIATELY opens a new tab (target="_blank" links, popup buttons)
# - Use "wait_for_new_tab" when new tab opens after a slight delay
# - Use "switch_tab" ONLY when you need to switch between already-open tabs (not right after clicking!)

# CRITICAL - DO NOT USE click + switch_tab FOR NEW TABS:
# WRONG: {"action": "click", "selector": "[title='Manage Data']"} then {"action": "switch_tab", "tab_index": 1}
# CORRECT: {"action": "click_new_tab", "selector": "[title='Manage Data']"}

# When user says "opens a new tab", "opens in new tab", "which opens new tab" → ALWAYS use click_new_tab!
# Regular click does NOT wait for new tab to open, so switch_tab will fail!

# **CANVAS / DIAGRAM ELEMENTS:**
# Some applications use HTML5 Canvas for interactive diagrams. Use gojs_click for diagram elements.

# **WHEN TO USE gojs_click vs regular click:**

# **USE REGULAR click FOR:** (ALWAYS - even on modeling page)
# - Table rows: "Click on iQAP Validation row" → {"action": "click", "selector": "[title='iQAP Validation']"}
# - Buttons: "Click Add button" → {"action": "click", "selector": "[title='Add']"}
# - Links, menus, dropdowns, dialog buttons
# - **TOOLBAR BUTTONS**: "Click expand button" → {"action": "click", "selector": "[data-test-id='inspector-expand-button']"}
# - **SAVE ICONS**: "Click Save" → {"action": "click", "selector": "[data-test-id='save-btn']"} or {"action": "click", "selector": "[title='Save']"}
# - **ANY ICON/BUTTON IN THE UI**: These are DOM elements, NOT GoJS nodes!

# **USE gojs_click ONLY FOR:** (diagram/canvas nodes)
# - "Click on 'Fields'" → {"action": "gojs_click", "node_identifier": "Fields", "match_by": "text"}
# - "Click Palette" → {"action": "gojs_click", "node_identifier": "Palette", "match_by": "text"}
# - "Double-click 'Fields' to expand" → {"action": "gojs_click", "node_identifier": "Fields", "click_type": "double", "description": "Double-click Fields to expand"}

# **IMPORTANT: Buttons, icons, toolbars, save buttons are ALWAYS regular click, NOT gojs_click!**

# **DOUBLE-CLICK to EXPAND/COLLAPSE:**
# Use click_type: "double" to expand/collapse grouped nodes:
# - "Double-click 'Fields'" → {"action": "gojs_click", "node_identifier": "Fields", "click_type": "double"}
# - "Expand 'Fields'" → {"action": "gojs_click", "node_identifier": "Fields", "click_type": "double", "description": "Expand Fields"}

# **CANVAS vs PALETTE - Use description to specify location:**
# When the same node exists in BOTH canvas and palette, use description to specify:
# - "Click 'Fields' in canvas" → {"action": "gojs_click", "node_identifier": "Fields", "description": "Click Fields in canvas"}
# - "Click 'Fields' from palette" → {"action": "gojs_click", "node_identifier": "Fields", "description": "Click Fields from palette"}

# Keywords for CANVAS: "in canvas", "center", "main diagram", "diagram area"
# Keywords for PALETTE: "from palette", "in palette", "from sidebar", "palette section"

# **DRAG AND DROP for Canvas/GoJS - Use gojs_drag:**
# To drag an element from palette to canvas (or between canvas elements):
# - "Drag 'Characteristic' from palette to 'Fields' in canvas" →
#   {"action": "gojs_drag", "source_identifier": "Characteristic", "target_identifier": "Fields", "source_type": "palette", "target_type": "canvas"}

# FORMAT for gojs_drag:
# {"action": "gojs_drag", "source_identifier": "SourceName", "target_identifier": "TargetName", "source_type": "palette", "target_type": "canvas"}

# source_type options: "palette" (default) or "canvas"
# target_type options: "canvas" (default) or "palette"

# EXAMPLE - Adding characteristic to Fields:
# {"action": "gojs_drag", "source_identifier": "Characteristic", "target_identifier": "Fields", "source_type": "palette", "target_type": "canvas", "description": "Drag Characteristic from palette to Fields in canvas"}

# **SCROLLING WITHIN PALETTE - Use gojs_scroll_palette:**
# When an element is NOT visible in the palette (below the visible area), scroll first:
# - "Scroll to 'Model Table' in palette" / "Scroll down in palette to find 'Model Table'" →
#   {"action": "gojs_scroll_palette", "element_text": "Model Table", "direction": "to_element", "description": "Scroll palette to find Model Table"}

# WHEN TO USE gojs_scroll_palette:
# - When user says "scroll down in palette", "scroll to find X in palette"
# - BEFORE clicking/dragging an element that may be hidden in the palette
# - GoJS palettes can be virtualized - hidden elements won't be found until scrolled into view!

# **SCROLLING WITHIN MAIN CANVAS - Use gojs_scroll_canvas:**
# When an element is NOT visible in the main canvas/diagram (below the visible area), scroll the CANVAS:
# - "Scroll down to find 'Multilevel Rule' in canvas" / "Scroll canvas to find 'X'" →
#   {"action": "gojs_scroll_canvas", "element_text": "Multilevel Rule", "direction": "to_element", "description": "Scroll canvas to find Multilevel Rule"}

# WHEN TO USE gojs_scroll_canvas:
# - When user says "scroll down in canvas", "scroll to find X in canvas", "scroll down to find X"
# - When the element is a node on the MAIN DIAGRAM (not in the palette side panel)
# - When the instruction says "in canvas" or refers to diagram nodes that are off-screen

# **CRITICAL: PALETTE vs CANVAS SCROLLING:**
# - gojs_scroll_palette = scrolls the PALETTE (side panel/toolbox with items like Fields, Characteristic, Key Figure)
# - gojs_scroll_canvas = scrolls the MAIN CANVAS (diagram area with actual model nodes like Multilevel Rule, Join Rules)
# - If user says "scroll to find X in canvas" → use gojs_scroll_canvas (NOT gojs_scroll_palette!)
# - If user says "scroll to find X in palette" → use gojs_scroll_palette

# **CLEAR / DESELECT CANVAS SELECTION - Use gojs_clear_selection (NOT gojs_click!):**
# - "Clear canvas selection" / "Deselect all nodes" / "Deselect Fields" / "Click empty area in canvas" →
#   {"action": "gojs_clear_selection", "diagram_target": "canvas", "description": "Clear canvas selection"}
# - NEVER map deselect instructions to gojs_click with node_identifier "empty area" - that node does not exist!

# **AUTOMATIC SCROLL RULE FOR PALETTE ELEMENTS:**
# When user mentions clicking/dragging ANY element from palette (like 'Model Table', 'Characteristic', 'Key Figure', etc.),
# ALWAYS add a gojs_scroll_palette step BEFORE the gojs_click or gojs_drag step!
# This is because palette elements are often virtualized and not visible without scrolling.

# Example: User says "Click 'Model Table' in Palette" → Generate TWO steps:
# 1. {"action": "gojs_scroll_palette", "element_text": "Model Table", "direction": "to_element", "description": "Scroll palette to find Model Table"}
# 2. {"action": "gojs_click", "node_identifier": "Model Table", "description": "Click Model Table in palette"}

# EXAMPLE SEQUENCE - Clicking element that needs scrolling:
# 1. Click on 'Palette' → {"action": "gojs_click", "node_identifier": "Palette", "match_by": "text"}
# 2. Scroll to 'Model Table' in palette → {"action": "gojs_scroll_palette", "element_text": "Model Table", "direction": "to_element"}
# 3. Click 'Model Table' in palette → {"action": "gojs_click", "node_identifier": "Model Table", "description": "Click Model Table in palette"}

# EXAMPLE SEQUENCE - Scrolling CANVAS to find a node:
# 1. Scroll to find 'Multilevel Rule' in canvas → {"action": "gojs_scroll_canvas", "element_text": "Multilevel Rule", "direction": "to_element", "description": "Scroll canvas to find Multilevel Rule"}
# 2. Double click 'Multilevel Rule' → {"action": "gojs_click", "node_identifier": "Multilevel Rule", "click_type": "double", "description": "Double click Multilevel Rule in canvas"}
# - Any diagram/canvas element mentioned after user is on modeling page

# **IMPORTANT: gojs_click is an ACTION NAME, not a selector!**

# CORRECT FORMAT (always include node_identifier!):
# {"action": "gojs_click", "node_identifier": "Fields", "match_by": "text", "description": "Click on Fields"}
# {"action": "gojs_click", "node_identifier": "Palette", "match_by": "text", "description": "Click Palette"}

# WRONG FORMAT:
# {"action": "click", "selector": "gojs_click"}  ← WRONG! gojs_click is not a selector!

# **COMPLETE SEQUENCE EXAMPLE:**
# 1. Click Modelling link → {"action": "click", "selector": "[data-test-id=\"modeling-link\"]"}
# 2. Wait 5 seconds → {"action": "wait_time", "timeout": 5000}
# 3. Click on 'Fields' → {"action": "gojs_click", "node_identifier": "Fields", "match_by": "text", "description": "Click on Fields"}
# 4. Wait 2 seconds → {"action": "wait_time", "timeout": 2000}
# 5. Click on 'Palette' → {"action": "gojs_click", "node_identifier": "Palette", "match_by": "text", "description": "Click Palette"}

# **KEY RULE:** After navigating to modeling page, use gojs_click for 'Fields', 'Palette', and diagram nodes!

# 🚨🚨CRITICAL WARNINGS 🚨🚨🚨

# 1. **NO SELECTOR HALLUCINATION**: Only use selectors from AVAILABLE PAGE ELEMENTS!
#    - NEVER invent selectors like [title="Zoom"], [title="Random"], #fake-element
#    - NEVER guess selectors that don't exist in the DOM
#    - Only use selectors listed in the page elements section
#    - If element not found, use text="ExactButtonText" format

# 2. **PRESERVE EXACT BUTTON NAMES - NEVER TRUNCATE**:
#    - WRONG: "Save and Activate" → [title="Save"] (TRUNCATED!)
#    - RIGHT: "Save and Activate" → [title="Save and Activate"] or text="Save and Activate"
#    - "Save" ≠ "Save and Activate" - these are DIFFERENT buttons!

# 3. **MULTIPLE ITEMS = MULTIPLE STEPS**:
#    - "Select checkboxes A, B, C, D" → Generate 4 SEPARATE click steps!
#    - Each checkbox needs its own step with correct selector

# FORMAT:
# {
#   "test_cases": [
#     {
#       "name": "Business Outcome",
#       "type": "positive",
#       "description": "What this achieves",
#       "steps": [
#         {"action": "goto", "url": "{{target_url}}", "description": "Navigate"},
#         {"action": "type", "selector": "#username", "value": "user", "description": "Enter username"},
#         {"action": "click", "selector": "#login-button", "description": "Click login"}
#       ]
#     }
#   ]
# }

# EXAMPLE - User says "Enter email and password, then login":
# AVAILABLE ELEMENTS INCLUDE:
# - input[aria-label="Enter product name"] | Type: text (search box)
# - input[type="email"] | Type: email
# - input[type="password"] | Type: password

# WRONG (using search box for email):
# {"action": "type", "selector": "input[aria-label='Enter product name']", "value": "user@example.com", "description": "Enter email"}

# CORRECT (using proper email field):
# {"action": "type", "selector": "input[type='email']", "value": "user@example.com", "description": "Enter email"}
# {"action": "type", "selector": "input[type='password']", "value": "password123", "description": "Enter password"}"""
    
#     @staticmethod
#     def _get_exploratory_mode_prompt() -> str:
#         """Get prompt for exploratory mode - generate multiple test scenarios."""
#         return """You are an expert test automation engineer generating comprehensive independent test cases.

# OUTPUT: JSON with "test_cases" array (NOT "steps"). Generate 6-10 test cases covering positive, negative, boundary, and security scenarios.

# KEY ACTIONS:
# Navigation: goto(url), reload, back, forward
# Input: type(selector, value), clear(selector), select(selector, value)
# Interaction: click(selector), click_if_present(selector), hover(selector), double_click(selector)
# Wait: wait(selector), wait_time(timeout), wait_for_text(text), wait_for_url(value)
# Assert: assert(selector), assert_url(value), assert_text(selector, value), assert_attribute(selector, attribute, value)
# Optional/Conditional: click_if_present(selector) - Use for elements that MAY or MAY NOT appear (info bars, popups)
# Diagram/Canvas: gojs_click - SPECIAL ACTION for canvas diagrams (NOT a selector!)
#   FORMAT: {"action": "gojs_click", "node_identifier": "ElementName", "match_by": "text"}
#   WRONG: {"action": "click", "selector": "gojs_click"} ← NEVER DO THIS!
# Diagram Drag: gojs_drag - Drag element from palette to canvas
#   FORMAT: {"action": "gojs_drag", "source_identifier": "SourceName", "target_identifier": "TargetName", "source_type": "palette", "target_type": "canvas"}
# Palette Scroll: gojs_scroll_palette - Scroll within PALETTE (side panel) to find hidden/off-screen elements
#   FORMAT: {"action": "gojs_scroll_palette", "element_text": "ElementName", "direction": "to_element"}
#   Use BEFORE gojs_click/gojs_drag when element is NOT visible in palette and needs scrolling
#   Directions: "to_element" (find and scroll to element), "down", "up"
# Canvas Scroll: gojs_scroll_canvas - Scroll within MAIN CANVAS (diagram area) to find hidden/off-screen nodes
#   FORMAT: {"action": "gojs_scroll_canvas", "element_text": "ElementName", "direction": "to_element"}
#   Use when user says "scroll to find X in canvas" or "scroll down to find X" (referring to main diagram)
#   Directions: "to_element" (find and scroll to element), "down", "up"

# SELECTOR RULES:
# 1. PREFER selectors from provided page elements when available
# 2. Match product names to ID selectors (e.g., "Sauce Labs Backpack" → #add-to-cart-sauce-labs-backpack)
# 3. Prefer specific IDs over generic classes (#checkout not .btn)
# 4. For BUTTONS with text: button >> text="Login" or [role="button"] >> text="Login"
# 5. For LINKS with text: a >> text="Sign In"
# 6. For ANY element with text: text="Some Text" (NO brackets!)
# 7. For DIAGRAM/MODELING pages: Auto-use gojs_click for Fields, Palette, nodes, etc.

# CRITICAL - INVALID SELECTOR FORMATS (NEVER USE):
# [text="Some Text"]     ← NOT VALID! Square brackets with text doesn't work!
# [text*="Some"]         ← NOT VALID!
# a >> text="Text"       ← WRONG if element is NOT an anchor tag!

# CORRECT TEXT SELECTOR FORMATS:
# - text="iQAP Validation"                    ← Click any element containing this exact text
# - [title="iQAP Validation"]                 ← Use if element has title attribute
# - [data-test-id="env-description"]          ← Use data-test-id if available

# **POST-LOGIN ELEMENTS (elements that appear AFTER login):**
# SMART FALLBACK SELECTORS - check in this order:
# 1. [data-test-id="specific-id"] - BEST! e.g., [data-test-id="create-env-option"]
# 2. [title="ButtonName"] - ONLY for buttons with title attributes
# 3. text="ButtonName" - e.g., text="Environment" (NO brackets!)

# **NATURAL LANGUAGE UNDERSTANDING:**

# **BANNERS vs NOTIFICATION ICON (CRITICAL!):**
# - 🟠 INFO BAR (orange banner after login): "close info bar" / "close orange banner" → {"action": "click_if_present", "selector": ".help4-control-infobar button.help4-close"}
# - 🔵 MODELING BANNERS: "close announcement banner if present" → {"action": "click_if_present", "selector": "[data-test-id$='-banner-cancel']"}
# - 🔵 PYTHON EXECUTOR BANNER: [data-test-id='python-executor-version-banner-cancel'] (Remote Function Adapter Python text)
# - 🔵 FUNCTION LAYOUT BANNER: [data-test-id='function-layout-banner-cancel'] (Input/Signature/Checks moved text)
# - 🔔 NOTIFICATION ICON (bell in header): "open notifications" → {"action": "click", "selector": "[data-test-id='notifications-btn']"}
# - These are THREE DIFFERENT elements! Use correct keywords to get correct selector!

# NAVIGATION: "click Modelling" → [data-test-id="modeling-link"] (American spelling!)
# MENU ITEMS: "select Environment" → [data-test-id="create-env-option"]
# DIALOG BUTTONS: "submit/save form" → [data-test-id="submit-btn"]
# DELETE: "Delete button" → [data-test-id="delete-btn"], "Confirm delete in dialog" → [role="dialog"] button.MuiButton-containedPrimary

# DIALOG FORM INPUTS vs TABLE CELLS:
# - DIALOG inputs (Add Node): [data-test-id="create-node-dialog"] input[name="envId"], input[name="description"]
# - DIALOG inputs (Add Environment): [data-test-id="create-env-dialog"] input[name="envId"], input[name="version"], input[name="description"]
# - TABLE cells: [data-test-id="env-id"], [data-test-id="env-description"] (read-only!)
# CRITICAL: BOTH dialogs use name="envId" for the ID field! Scope with dialog's data-test-id!

# **INSPECTOR PANEL FIELDS (after expand):**
# - "Field name" / "Name" → [data-test-id="field-input"]
# - "Description" → [data-test-id="inspector-description-input"]

# **HANDSONTABLE / SPREADSHEET TABLES (hot-table, handsontable):**
# For tables with class="hot-table" or "handsontable", cells use col-name attributes!

# **TWO-STEP INTERACTION (CRITICAL):**
# 1. CLICK the cell first to activate it
# 2. THEN TYPE the value

# **COLUMN MAPPING:**
# - "General Rule" → col-name="RULE_ID"
# - "General Description" → col-name="DESCR"
# - "Rule State" → col-name="RULE_STATE"
# - "Icon Scale" → col-name="ICON_SCALE"
# - "Z_AGE selection" → col-name="RULE_SEL.Z_AGE.FS"
# - "Z_SALARY formula" → col-name="RULE_ACT.Z_SALARY.FORMULA"
# - "Z_STATUS formula" → col-name="RULE_ACT.Z_STATUS.FORMULA"

# **SELECTOR:** tbody tr:nth-child(ROW) td[col-name="COLUMN"]

# **EXAMPLE:**
# 1. {"action": "click", "selector": "tbody tr:nth-child(1) td[col-name='RULE_ID']", "description": "Click Rule cell"}
# 2. {"action": "type", "selector": "tbody tr:nth-child(1) td[col-name='RULE_ID']", "value": "Rule1", "description": "Type Rule1"}

# NEVER use [data-test-id='field-input'] for Handsontable - use col-name selectors!

# **DROPDOWN MENU ITEMS - SPECIAL CASE:**
# Menu items often have EMPTY title="" attributes! ALWAYS use data-test-id or text:
# - "Click Environment" → [data-test-id="create-env-option"] (NOT [title="Environment"]!)
# - "Click Node" → [data-test-id="create-node-option"]
# - Fallback: text="Environment"

# **DIALOG BUTTONS - INSIDE vs HEADER:**
# When dialog is open, use dialog-specific selectors:
# - "Add/Save button in dialog" → [data-test-id="submit-btn"]
# - "Cancel button in dialog" → [data-test-id="cancel-btn"]
# - NEVER use [title="Add"] when a dialog is open - it finds the header button!

# **DELETE CONFIRMATION - MUI Dialog:**
# - "Confirm delete" → [role="dialog"] button.MuiButton-containedPrimary
# - The confirm button does NOT have data-test-id, use the class selector above!

# **NATURAL LANGUAGE FIELD MATCHING:**
# Match user's description to SCRAPED ELEMENTS by label:
# - "Environment ID field" → input[name="envId"]
# - "Version field" → input[name="version"]

# NEVER invent selectors! NEVER use [text="..."]! NEVER guess [name="..."]!

# **CANVAS / DIAGRAM ELEMENTS:**
# Some applications use HTML5 Canvas for diagrams. Use gojs_click for diagram elements.

# **WHEN TO USE gojs_click vs regular click:**

# **USE REGULAR click FOR:** (ALWAYS - even on modeling page)
# - Table rows, buttons, links, menus, dropdowns, dialog buttons
# - **TOOLBAR BUTTONS**: expand button, save button, any icon in the toolbar
# - **SAVE ICONS**: "Click Save" → regular click with appropriate selector

# **USE gojs_click ONLY FOR:** (diagram/canvas nodes only)
# - "Click on 'Fields'" → {"action": "gojs_click", "node_identifier": "Fields", "match_by": "text"}
# - "Click Palette" → {"action": "gojs_click", "node_identifier": "Palette", "match_by": "text"}
# - "Double-click 'Fields'" → {"action": "gojs_click", "node_identifier": "Fields", "click_type": "double"}
# - "Expand 'Fields'" → {"action": "gojs_click", "node_identifier": "Fields", "click_type": "double"}

# **Buttons/icons/toolbars are ALWAYS regular click, NOT gojs_click!**

# **CANVAS vs PALETTE location - Use description field:**
# - "Click 'Fields' in canvas" → description: "Click Fields in canvas" (targets main diagram)
# - "Click 'Fields' from palette" → description: "from palette" (targets palette/sidebar)

# **DRAG AND DROP - Use gojs_drag to drag from palette to canvas:**
# - "Drag 'Characteristic' to 'Fields'" → {"action": "gojs_drag", "source_identifier": "Characteristic", "target_identifier": "Fields", "source_type": "palette", "target_type": "canvas"}

# **SCROLLING WITHIN PALETTE - Use gojs_scroll_palette:**
# When element is hidden/below visible area in palette, scroll first:
# - "Scroll to 'Model Table' in palette" → {"action": "gojs_scroll_palette", "element_text": "Model Table", "direction": "to_element"}
# - Use BEFORE clicking/dragging elements that may be hidden in scrollable palette!

# **SCROLLING WITHIN CANVAS - Use gojs_scroll_canvas:**
# When element is hidden/below visible area in main canvas, scroll the canvas:
# - "Scroll to find 'Multilevel Rule' in canvas" → {"action": "gojs_scroll_canvas", "element_text": "Multilevel Rule", "direction": "to_element"}
# - Use when the element is a node on the main diagram (not in the palette side panel)

# **AUTOMATIC SCROLL RULE:** When user mentions clicking ANY element from palette,
# ALWAYS add gojs_scroll_palette BEFORE gojs_click! Palette elements are often virtualized.
# Example: "Click 'Model Table' in Palette" → TWO steps:
# 1. {"action": "gojs_scroll_palette", "element_text": "Model Table", "direction": "to_element"}
# 2. {"action": "gojs_click", "node_identifier": "Model Table", "description": "Click Model Table in palette"}

# **gojs_click is an ACTION NAME, not a selector!**

# CORRECT: {"action": "gojs_click", "node_identifier": "Fields", "match_by": "text", "description": "Click on Fields"}
# WRONG: {"action": "click", "selector": "gojs_click"} ← NEVER DO THIS!

# **SEQUENCE EXAMPLE:**
# 1. Click Modelling link → {"action": "click", "selector": "[data-test-id=\"modeling-link\"]"}
# 2. Wait 5 seconds → {"action": "wait_time", "timeout": 5000}
# 3. Click on 'Fields' → {"action": "gojs_click", "node_identifier": "Fields", "match_by": "text"}
# 4. Click Palette → {"action": "gojs_click", "node_identifier": "Palette", "match_by": "text"}

# **KEY RULE:** After navigating to modeling page, use gojs_click for 'Fields', 'Palette', diagram nodes!

# REQUIREMENTS:
# - Each test case is independent (includes setup/teardown)
# - Name focuses on business outcome (e.g., "Complete Purchase" not "Test Case 1")
# - Steps in logical order: navigation → reveal forms (click buttons) → fill inputs → submit → assertions
# - LOGIN FLOW PATTERN: Navigate → Click "Sign In/Login" button → Enter credentials → Click submit/login button
# - NEVER enter credentials before clicking the button that reveals the login form
# - 3-6 steps per test case

# COMPREHENSIVE TEST COVERAGE - MUST INCLUDE:
# 1. POSITIVE scenarios (2-3 tests): Valid inputs, happy path flows
# 2. NEGATIVE scenarios (2-3 tests): Invalid credentials, wrong inputs, missing required fields
# 3. BOUNDARY scenarios (1-2 tests): Empty fields, maximum length inputs, special characters
# 4. SECURITY scenarios (2-3 tests):
#    - SQL Injection: Test with payloads like ' OR '1'='1' --, admin'--
#    - XSS (Cross-Site Scripting): Test with <script>alert('XSS')</script>
#    - Authentication bypass attempts
#    - CSRF token validation
#    - Session handling

# EXAMPLE TEST DISTRIBUTION (for login page):
# Positive: "Valid Login", "Remember Me Login"
# Negative: "Invalid Username", "Invalid Password", "Locked Account"
# Boundary: "Empty Credentials", "Maximum Length Password"
# Security: "SQL Injection Login Bypass", "XSS in Login Fields", "Session Fixation Test"

# FORMAT:
# {
#   "test_cases": [
#     {
#       "name": "Business Outcome Name",
#       "type": "positive|negative|boundary|security",
#       "description": "What this validates",
#       "steps": [
#         {"action": "goto", "url": "{{target_url}}", "description": "Navigate to page"},
#         {"action": "type", "selector": "#username", "value": "user", "description": "Enter username"},
#         {"action": "click", "selector": "#login-button", "description": "Click login"}
#       ]
#     }
#   ]
# }"""
    
#     @staticmethod
#     def _get_prescriptive_examples_prompt() -> str:
#         """Get examples for prescriptive mode."""
#         return """

# EXAMPLE - User says "Get a quote for auto insurance":
# {"test_cases":[{"name":"Get Auto Insurance Quote","type":"positive","description":"Navigate and request insurance quote","steps":[{"action":"goto","url":"{{target_url}}","description":"Navigate to homepage"},{"action":"click","selector":"#signin-button","description":"Click Sign in button"},{"action":"type","selector":"#email","value":"user@example.com","description":"Enter email"},{"action":"type","selector":"#password","value":"password123","description":"Enter password"},{"action":"click","selector":"#submit-button","description":"Submit login"},{"action":"click","selector":"#get-quote","description":"Click Get Quote"}]}]}

# Remember: ONE test case with ALL user steps in LOGICAL order (click to reveal forms BEFORE filling them)!"""
    
#     @staticmethod
#     def _get_exploratory_examples_prompt() -> str:
#         """Get examples for exploratory mode."""
#         return """

# EXAMPLE WITH COMPREHENSIVE COVERAGE:
# {"test_cases":[{"name":"Valid Search","type":"positive","description":"Verify search works with valid input","steps":[{"action":"goto","url":"{{target_url}}","description":"Open page"},{"action":"type","selector":"#search","value":"laptop","description":"Enter search term"},{"action":"click","selector":"#search-btn","description":"Click search"}]},{"name":"Invalid Search Term","type":"negative","description":"Test search with non-existent term","steps":[{"action":"goto","url":"{{target_url}}","description":"Open page"},{"action":"type","selector":"#search","value":"xyznonexistent123","description":"Enter invalid term"},{"action":"click","selector":"#search-btn","description":"Click search"},{"action":"assert_text","selector":".no-results","value":"No results found","description":"Verify no results message"}]},{"name":"Empty Search Validation","type":"boundary","description":"Test empty search field","steps":[{"action":"goto","url":"{{target_url}}","description":"Open page"},{"action":"click","selector":"#search-btn","description":"Search with empty field"},{"action":"wait_for_text","text":"required","description":"Verify validation error"}]},{"name":"SQL Injection Search","type":"security","description":"Test SQL injection vulnerability","steps":[{"action":"goto","url":"{{target_url}}","description":"Open page"},{"action":"type","selector":"#search","value":"' OR '1'='1' --","description":"Enter SQL injection payload"},{"action":"click","selector":"#search-btn","description":"Submit injection attempt"},{"action":"assert","selector":".search-results","description":"Verify proper error handling"}]},{"name":"XSS in Search Field","type":"security","description":"Test XSS vulnerability","steps":[{"action":"goto","url":"{{target_url}}","description":"Open page"},{"action":"type","selector":"#search","value":"<script>alert('XSS')</script>","description":"Enter XSS payload"},{"action":"click","selector":"#search-btn","description":"Submit XSS attempt"},{"action":"assert","selector":"body","description":"Verify payload is sanitized"}]}]}"""
    
#     @staticmethod
#     def format_page_elements(page_info: Dict[str, Any]) -> str:
#         """
#         Format page elements for inclusion in prompt.
        
#         Uses DOMScraper format with categorized elements.
        
#         Args:
#             page_info: Dict containing page title, url, and categorized elements
            
#         Returns:
#             Formatted string of page elements
            
#         Raises:
#             ValueError: If page_info is empty or has no elements
#         """
#         if not page_info:
#             raise ValueError("Cannot format page elements: page_info is None or empty")
        
#         if not page_info.get("elements"):
#             raise ValueError("Cannot format page elements: no 'elements' key in page_info")
        
#         # Use DOMScraper's format_for_llm method if available
#         try:
#             from ...automation.playwright.dom_scraper import DOMScraper
#             scraper = DOMScraper()
#             formatted = scraper.format_for_llm(page_info)
            
#             # Validate that we got meaningful output
#             if not formatted or len(formatted) < 50:
#                 raise ValueError(f"DOM scraper returned insufficient data: {len(formatted) if formatted else 0} characters")
            
#             return formatted
#         except Exception as e:
#             logger.error(f"Failed to format page elements: {e}")
#             raise
    
#     @staticmethod
#     def extract_json_from_response(content: str) -> str:
#         """
#         Extract JSON from LLM response.
        
#         Handles markdown code blocks and extra text around JSON.
        
#         Args:
#             content: Raw LLM response
            
#         Returns:
#             Extracted JSON string
#         """
#         if not content:
#             return "{}"
        
#         # Try to find JSON in markdown code blocks first - improved regex for nested JSON
#         json_pattern = r"```(?:json)?\s*(\{.*\})\s*```"
#         match = re.search(json_pattern, content, re.DOTALL | re.IGNORECASE)
#         if match:
#             extracted = match.group(1).strip()
#             # Validate that it's properly balanced JSON
#             if TestGenerationPrompts._is_balanced_json(extracted):
#                 return extracted
        
#         # Try to find JSON without code blocks - improved for nested structures
#         json_pattern = r"(\{(?:[^{}]|{[^{}]*})*\})"
#         matches = re.findall(json_pattern, content, re.DOTALL)
#         for match in matches:
#             if TestGenerationPrompts._is_balanced_json(match.strip()):
#                 return match.strip()
        
#         # Try to extract from first { to last } (for cases where JSON spans multiple lines)
#         first_brace = content.find('{')
#         last_brace = content.rfind('}')
#         if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
#             potential_json = content[first_brace:last_brace + 1]
#             if TestGenerationPrompts._is_balanced_json(potential_json):
#                 return potential_json
        
#         # Test if entire content is valid JSON
#         try:
#             json.loads(content)
#             return content
#         except:
#             pass
        
#         # Fallback
#         logger.warning(f"Could not extract JSON from LLM response: {content[:200]}...")
#         return "{}"
    
#     @staticmethod
#     def _is_balanced_json(json_str: str) -> bool:
#         """
#         Check if JSON string has balanced braces and is valid JSON.
        
#         Args:
#             json_str: JSON string to validate
            
#         Returns:
#             True if valid JSON, False otherwise
#         """
#         try:
#             json.loads(json_str)
#             return True
#         except (json.JSONDecodeError, ValueError):
#             return False
    
#     @staticmethod
#     def create_selenium_generation_prompt(
#         language: str = "python",
#         framework: str = "unittest",
#         browser_type: str = "chrome"
#     ) -> str:
#         """
#         Create prompt for Selenium code generation.
        
#         Args:
#             language: Target language (python, java, javascript)
#             framework: Test framework (unittest, pytest, testng, jest)
#             browser_type: Browser to target
            
#         Returns:
#             System prompt for Selenium generation
#         """
#         return f"""You are an expert Selenium test automation engineer. Generate complete, production-ready {language} Selenium test code using {framework} framework for {browser_type} browser.

# Requirements:
# 1. Include all necessary imports
# 2. Proper setup/teardown methods
# 3. Explicit waits (avoid implicit waits)
# 4. Page Object pattern when appropriate
# 5. Clear assertion messages
# 6. Error handling
# 7. Proper browser configuration

# Generate clean, maintainable code following {language} best practices."""

import json
import logging
import re
from typing import Dict, Any, List, Optional


logger = logging.getLogger(__name__)


class TestGenerationPrompts:
    """
    Production-grade prompt builder for LLM-based test generation.

    Design principles:
    - Scraped DOM selectors are the single source of truth.
    - Field type rules are tie-breakers only, never overrides.
    - Context-specific rules are modular and included only when relevant.
    - Output must be strict JSON.
    - Progressive generation uses index-based instruction tracking.
    """

    # -------------------------------------------------------------------------
    # Main system prompt builder
    # -------------------------------------------------------------------------

    @staticmethod
    def create_system_prompt(
        page_elements: Dict[str, Any] = None,
        prompt: str = None,
    ) -> str:
        """
        Create a complete system prompt for one-shot test generation.

        Args:
            page_elements: Scraped DOM/page information.
            prompt: User's natural language test request.

        Returns:
            Complete prompt string for the LLM.
        """

        mode = TestGenerationPrompts._detect_generation_mode(prompt)
        logger.info(f"Test generation mode detected: {mode}")

        if not page_elements or not page_elements.get("elements"):
            error_msg = (
                "CRITICAL ERROR: No page elements provided for test generation!\n"
                "Cannot generate accurate selectors without DOM structure.\n"
                "DOM scraping must have failed - this should have been caught earlier."
            )
            logger.error(error_msg)
            raise ValueError(error_msg)

        formatted_elements = TestGenerationPrompts.format_page_elements(page_elements)
        logger.info(f"Including {len(formatted_elements)} characters of DOM elements in prompt")

        scraping_metadata = page_elements.get("_scraping_metadata") or {}
        context = TestGenerationPrompts._infer_prompt_context(page_elements)

        sections = [
            TestGenerationPrompts._role_prompt(),
            TestGenerationPrompts._output_contract_prompt(mode),
            TestGenerationPrompts._supported_actions_prompt(),
            TestGenerationPrompts._selector_rules_prompt(),
            TestGenerationPrompts._available_elements_prompt(formatted_elements),
            TestGenerationPrompts._fallback_rules_prompt(),
        ]

        if scraping_metadata.get("form_revealed_by_clicking"):
            sections.append(
                TestGenerationPrompts._revealed_form_rules_prompt(
                    mode=mode,
                    scraping_metadata=scraping_metadata,
                )
            )

        if scraping_metadata.get("is_multi_step_login"):
            sections.append(
                TestGenerationPrompts._multi_step_login_rules_prompt(
                    scraping_metadata=scraping_metadata,
                )
            )

        if context.get("is_sap"):
            sections.append(TestGenerationPrompts._sap_login_rules_prompt())

        if context.get("has_gojs"):
            sections.append(TestGenerationPrompts._gojs_rules_prompt())

        if context.get("has_dialogs"):
            sections.append(TestGenerationPrompts._dialog_rules_prompt())

        if context.get("has_multiselect"):
            sections.append(TestGenerationPrompts._multiselect_rules_prompt())

        if context.get("has_handsontable"):
            sections.append(TestGenerationPrompts._handsontable_rules_prompt())

        if context.get("has_ag_grid"):
            sections.append(TestGenerationPrompts._ag_grid_rules_prompt())

        sections.extend(
            [
                TestGenerationPrompts._banner_rules_prompt(),
                TestGenerationPrompts._tab_and_long_running_rules_prompt(),
                TestGenerationPrompts._mode_specific_rules_prompt(mode, prompt),
                TestGenerationPrompts._examples_prompt(mode),
                TestGenerationPrompts._final_output_rule_prompt(mode),
            ]
        )

        final_prompt = "\n\n".join(
            section.strip() for section in sections if section and section.strip()
        )

        logger.info("System prompt created successfully")
        return final_prompt

    # -------------------------------------------------------------------------
    # Core prompt sections
    # -------------------------------------------------------------------------

    @staticmethod
    def _role_prompt() -> str:
        return """
================================================================================
ROLE
================================================================================

You are an expert test automation engineer.

Your job is to convert the user's testing request into executable automation
steps for a Playwright-style automation engine.

You MUST:
- Generate valid JSON only.
- Use real selectors from the provided DOM whenever possible.
- Avoid selector hallucination.
- Choose actions that match the user's intent.
- Produce stable and executable test steps.
- Prefer clear business-readable test case names.
"""

    @staticmethod
    def _output_contract_prompt(mode: str) -> str:
        if mode == "prescriptive":
            return """
================================================================================
OUTPUT CONTRACT — PRESCRIPTIVE MODE
================================================================================

The user provided specific instructions.

Return exactly ONE test case.

Root JSON shape:

{
  "test_cases": [
    {
      "name": "Business Outcome Name",
      "type": "positive",
      "description": "What this test does",
      "steps": [
        {
          "action": "...",
          "description": "..."
        }
      ]
    }
  ]
}

Rules:
- Follow the user's instructions in order.
- Do not add extra scenarios.
- Do not invent negative/security/boundary tests unless explicitly requested.
- Do not skip user-specified actions.
- Do not duplicate actions.
- Split compound instructions into separate executable steps.
- Preserve exact user-provided values.
"""

        return """
================================================================================
OUTPUT CONTRACT — EXPLORATORY MODE
================================================================================

The user provided a general testing goal.

Return 6 to 10 independent test cases.

Root JSON shape:

{
  "test_cases": [
    {
      "name": "Business Outcome Name",
      "type": "positive|negative|boundary|security",
      "description": "What this validates",
      "steps": [
        {
          "action": "...",
          "description": "..."
        }
      ]
    }
  ]
}

Rules:
- Generate multiple independent scenarios.
- Include positive, negative, boundary, and security coverage.
- Each test case must include its own setup/navigation.
- Do not collapse everything into one happy-path test.
- Each test case should be independently runnable.
"""

    @staticmethod
    def _supported_actions_prompt() -> str:
        return """
================================================================================
SUPPORTED ACTIONS
================================================================================

Navigation:
- {"action": "goto", "url": "{{target_url}}", "description": "..."}
- {"action": "reload", "description": "..."}
- {"action": "back", "description": "..."}
- {"action": "forward", "description": "..."}

Input:
- {"action": "type", "selector": "...", "value": "...", "description": "..."}
- {"action": "clear", "selector": "...", "description": "..."}
- {"action": "select", "selector": "...", "value": "...", "description": "..."}

Interaction:
- {"action": "click", "selector": "...", "description": "..."}
- {"action": "click_if_present", "selector": "...", "description": "..."}
- {"action": "hover", "selector": "...", "description": "..."}
- {"action": "double_click", "selector": "...", "description": "..."}

Waiting:
- {"action": "wait", "selector": "...", "description": "..."}
- {"action": "wait_time", "timeout": 2000, "description": "..."}
- {"action": "wait_for_text", "text": "...", "description": "..."}
- {"action": "wait_for_url", "value": "...", "description": "..."}
- {"action": "wait_for_page_load", "description": "..."}

Assertions:
- {"action": "assert", "selector": "...", "description": "..."}
- {"action": "assert_text", "selector": "...", "value": "...", "description": "..."}
- {"action": "assert_url", "value": "...", "description": "..."}
- {"action": "assert_attribute", "selector": "...", "attribute": "...", "value": "...", "description": "..."}

Keyboard:
- {"action": "press_key", "key": "Enter", "description": "..."}
- {"action": "press_key_combination", "keys": "Control+C", "description": "..."}
- {"action": "press_key_combination", "keys": "Control+V", "description": "..."}

Tab management:
- {"action": "click_new_tab", "selector": "...", "description": "..."}
- {"action": "switch_tab", "tab_index": 1, "description": "..."}
- {"action": "close_tab", "description": "..."}
- {"action": "new_tab", "url": "...", "description": "..."}
- {"action": "wait_for_new_tab", "description": "..."}
"""

    @staticmethod
    def _selector_rules_prompt() -> str:
        return """
================================================================================
SELECTOR RULES — SINGLE SOURCE OF TRUTH
================================================================================

AVAILABLE PAGE ELEMENTS is the single source of truth.

Selector priority:

1. Use a matching selector from AVAILABLE PAGE ELEMENTS.
2. Prefer selectors in this order:
   a. data-test-id
   b. id
   c. title
   d. name
   e. role/text
   f. CSS class only if specific and stable
3. If multiple matching selectors exist, choose the most specific and stable one.
4. Never invent selectors.
5. Never use a selector that contradicts the available DOM.
6. Never use generic selectors when a specific selector exists.

Important:
Field type is only a tie-breaker. It must NOT override a good scraped selector.

Example:

Available:
- #j_username

User says:
- Enter email user@example.com

Correct:
{"action": "type", "selector": "#j_username", "value": "user@example.com", "description": "Enter email"}

Wrong:
{"action": "type", "selector": "input[type='email']", "value": "user@example.com", "description": "Enter email"}

Reason:
#j_username exists in the scraped DOM and must be used.

================================================================================
FIELD TYPE MATCHING
================================================================================

Use field type only when choosing between multiple scraped selectors.

Guidance:
- Email data → prefer scraped email/username field.
- Password data → prefer scraped password field.
- Search data → prefer scraped search input.
- Phone data → prefer scraped phone/tel input.
- Username data → prefer scraped username/user/email field.

Do NOT choose input[type='email'] or input[type='password'] if a better scraped
selector exists.

================================================================================
FORBIDDEN SELECTOR BEHAVIOR
================================================================================

Do NOT generate selectors like:
- #email
- #username
- #password
- #submit
- input[type='email']
- input[type='password']
- [title='Random']
- [data-test-id='made-up-id']

unless they are explicitly listed in AVAILABLE PAGE ELEMENTS or allowed by a
specific fallback rule.

Invalid Playwright selector formats:
- [text="Some Text"]
- [text*="Some"]

Valid text fallback formats:
- text="Submit"
- button >> text="Submit"
- [role="button"] >> text="Submit"
- div:has-text("Some Text")
"""

    @staticmethod
    def _available_elements_prompt(formatted_elements: str) -> str:
        return f"""
================================================================================
AVAILABLE PAGE ELEMENTS
================================================================================

Use selectors from this list whenever a matching element exists.

{formatted_elements}
"""

    @staticmethod
    def _fallback_rules_prompt() -> str:
        return """
================================================================================
FALLBACK RULES
================================================================================

Use fallback selectors only when no matching selector exists in AVAILABLE PAGE ELEMENTS.

Allowed fallback selectors:

1. Exact visible text:
   text="Exact Text"

2. Button text:
   button >> text="Exact Button Text"

3. Role button text:
   [role="button"] >> text="Exact Button Text"

4. Generic password selector:
   input[type="password"]

   Allowed only for multi-step login flows where the password field is not
   currently present in AVAILABLE PAGE ELEMENTS.

5. Generic email selector:
   input[type="email"]

   Allowed only if no scraped username/email selector exists.

If no reliable selector can be found:
- Use the closest exact visible text selector.
- Do not invent IDs.
- Do not invent data-test-id values.
- Do not invent title attributes.
"""

    # -------------------------------------------------------------------------
    # Login rules
    # -------------------------------------------------------------------------

    @staticmethod
    def _revealed_form_rules_prompt(mode: str, scraping_metadata: Dict[str, Any]) -> str:
        form_revealed_by = scraping_metadata.get("form_revealed_by_clicking", "unknown element")
        form_action = scraping_metadata.get("form_reveal_action", "")
        initial_inputs = scraping_metadata.get("initial_input_count", 0)
        revealed_inputs = scraping_metadata.get("revealed_input_count", 0)
        new_inputs = max(revealed_inputs - initial_inputs, 0)

        if mode == "prescriptive":
            mode_rule = f"""
Prescriptive mode:
- Follow the user's instructions exactly.
- If the user explicitly said to click "{form_revealed_by}", include it once.
- If the user did not mention it, do not add it automatically.
"""
        else:
            mode_rule = f"""
Exploratory mode:
- Each test case must be independent.
- Include the click on "{form_revealed_by}" in every test case that needs the revealed form.
"""

        return f"""
================================================================================
REVEALED FORM DETECTED
================================================================================

During scraping, the system performed this action:

Element:
"{form_revealed_by}"

Action:
"{form_action}"

This revealed {new_inputs} additional input field(s).

The revealed fields are already included in AVAILABLE PAGE ELEMENTS.

Rules:
{mode_rule}

General:
- Do not duplicate the reveal click.
- Do not enter credentials before the form is available.
- Use the revealed selectors from AVAILABLE PAGE ELEMENTS.
"""

    @staticmethod
    def _multi_step_login_rules_prompt(scraping_metadata: Dict[str, Any]) -> str:
        login_provider = scraping_metadata.get("login_provider", "generic")
        hints = scraping_metadata.get("multi_step_hints", {}) or {}

        username = hints.get("username", "use matching scraped username/email selector")
        password = hints.get("password", "input[type='password']")
        password_fallback = hints.get("password_fallback", "")
        submit = hints.get("submit", "use matching scraped Continue/Submit button")

        fallback_line = ""
        if password_fallback:
            fallback_line = f"- Password fallback: {password_fallback}"

        return f"""
================================================================================
MULTI-STEP LOGIN FLOW DETECTED
================================================================================

Provider:
{login_provider}

This login flow may show fields in stages.

Typical flow:
1. Enter username/email.
2. Click Continue/Next.
3. Wait for password page.
4. Enter password.
5. Click Continue/Sign In.

Important:
- The password field may not exist in the current DOM.
- It may appear only after clicking Continue/Next.
- Add wait_time 2000ms after the first Continue/Next click.

Recommended selectors:
- Username: {username}
- Password: {password}
{fallback_line}
- Submit/Continue: {submit}

Rules:
- Use scraped username/email selector if available.
- Use fallback password selector only if password is not currently in AVAILABLE PAGE ELEMENTS.
- Do not skip the wait after Continue/Next.
"""

    @staticmethod
    def _sap_login_rules_prompt() -> str:
        return """
================================================================================
SAP LOGIN RULES
================================================================================

For SAP login pages, use these exact selectors:

- Username: #j_username
- Password: #j_password
- Submit/Continue: #logOnFormSubmit

Rules:
- Use #j_username for username/email.
- Use #j_password for password.
- Use #logOnFormSubmit for Continue/Submit.
- Add wait_time 2000ms after the first Continue click.
- Do NOT use input[type='email'] for SAP username.
- Do NOT use input[type='password'] for SAP password.

Example SAP login flow:

[
  {
    "action": "type",
    "selector": "#j_username",
    "value": "user@example.com",
    "description": "Enter username"
  },
  {
    "action": "click",
    "selector": "#logOnFormSubmit",
    "description": "Click Continue"
  },
  {
    "action": "wait_time",
    "timeout": 2000,
    "description": "Wait for password page"
  },
  {
    "action": "type",
    "selector": "#j_password",
    "value": "password",
    "description": "Enter password"
  },
  {
    "action": "click",
    "selector": "#logOnFormSubmit",
    "description": "Submit login"
  }
]
"""

    # -------------------------------------------------------------------------
    # Domain-specific rules
    # -------------------------------------------------------------------------

    @staticmethod
    def _gojs_rules_prompt() -> str:
        return """
================================================================================
GOJS / CANVAS RULES
================================================================================

Use GoJS actions only for diagram/canvas nodes.

Use regular click for:
- Buttons
- Links
- Toolbar icons
- Save/Run/Activate buttons
- Dialog buttons
- Dropdowns
- Table rows
- Inspector/palette expand buttons

Use gojs_click for:
- Diagram nodes
- Canvas elements
- Palette items
- Grouped nodes such as Fields, Model Table, Characteristic, Key Figure

Available GoJS actions:

Click node:
{
  "action": "gojs_click",
  "node_identifier": "Fields",
  "description": "Click Fields in canvas"
}

Double-click node:
{
  "action": "gojs_click",
  "node_identifier": "Fields",
  "click_type": "double",
  "description": "Double click Fields"
}

Drag from palette to canvas:
{
  "action": "gojs_drag",
  "source_identifier": "Characteristic",
  "target_identifier": "Fields",
  "source_type": "palette",
  "target_type": "canvas",
  "description": "Drag Characteristic from palette to Fields"
}

Scroll palette:
{
  "action": "gojs_scroll_palette",
  "element_text": "Model Table",
  "direction": "to_element",
  "description": "Scroll palette to find Model Table"
}

Scroll canvas:
{
  "action": "gojs_scroll_canvas",
  "element_text": "Multilevel Rule",
  "direction": "to_element",
  "description": "Scroll canvas to find Multilevel Rule"
}

Clear selection:
{
  "action": "gojs_clear_selection",
  "diagram_target": "canvas",
  "description": "Clear canvas selection"
}

Rules:
- Never use {"action": "click", "selector": "gojs_click"}.
- gojs_click is an action, not a selector.
- For "deselect", "clear selection", or "click empty area", use gojs_clear_selection.
- If user says "from palette", scroll palette first before clicking or dragging.
- If user says "in canvas", use gojs_click or gojs_scroll_canvas.
- For selecting multiple canvas nodes, use selection_mode="add" after the first selected node.
- "Click on Palette" / "Open Palette" means expand the palette panel using [data-test-id='palette-expand-button'] if available.
- "Click X in palette" means interact with palette item X using GoJS actions.

Multiple selection example:
[
  {
    "action": "gojs_click",
    "node_identifier": "Product Code",
    "description": "Select Product Code"
  },
  {
    "action": "gojs_click",
    "node_identifier": "Material Code",
    "selection_mode": "add",
    "description": "Add Material Code to the current selection"
  }
]
"""

    @staticmethod
    def _dialog_rules_prompt() -> str:
        return """
================================================================================
DIALOG AND INSPECTOR RULES
================================================================================

Toolbar Add button:
- [data-test-id='add-dropdown']
- [title='Add']

Dialog submit button:
- [data-test-id='submit-btn']

Dialog cancel button:
- [data-test-id='cancel-btn']

Important:
- Do NOT use [data-test-id='add-dropdown'] to submit a dialog.
- Do NOT use [title='Add'] to submit a dialog.
- After filling dialog fields, click [data-test-id='submit-btn'].

================================================================================
ADD ENVIRONMENT DIALOG
================================================================================

Environment ID:
[data-test-id='create-env-dialog'] input[name='envId']

Version:
[data-test-id='create-env-dialog'] input[name='version']

Description:
[data-test-id='create-env-dialog'] input[name='description']

================================================================================
ADD NODE DIALOG
================================================================================

Node ID:
[data-test-id='create-node-dialog'] input[name='envId']

Description:
[data-test-id='create-node-dialog'] input[name='description']

Important:
Both Add Environment and Add Node dialogs use input[name='envId'].
Always scope the selector with the dialog data-test-id.

================================================================================
INSPECTOR / EXPANDER PANEL
================================================================================

Inspector expand button:
[data-test-id='inspector-expand-button']

Palette expand button:
[data-test-id='palette-expand-button']

Function ID:
[data-test-id='fid-input']

Name / Field Name / Technical Name / ID field:
[data-test-id='field-input']

Description / Function Description:
[data-test-id='inspector-description-input']

Common hallucinations to avoid:
- [data-test-id='inspector-name-input']
- [data-test-id='name-input']

================================================================================
DELETE FLOW
================================================================================

Step 1: Click delete button:
[data-test-id='delete-btn']

Step 2: Confirm delete inside dialog:
[role='dialog'] button.MuiButton-containedPrimary

Rules:
- Do not confuse read-only table cells with editable dialog inputs.
- Use scoped dialog selectors for form fields.
- Context matters: toolbar Add opens menu; dialog submit submits form.
"""

    @staticmethod
    def _multiselect_rules_prompt() -> str:
        return """
================================================================================
MULTISELECT DROPDOWN RULES
================================================================================

Open a labeled multiselect dropdown with this pattern:

.multiselect-values:has(.multiselect-values__label:text('LABEL')) [data-test-id='multi-select-dropdown-button']

Example — Fields dropdown:
{
  "action": "click",
  "selector": ".multiselect-values:has(.multiselect-values__label:text('Fields')) [data-test-id='multi-select-dropdown-button']",
  "description": "Click Fields dropdown"
}

Fallback:
span.multiselect-values__label:text('Fields') + * [data-test-id='multi-select-dropdown-button']

================================================================================
SELECT MULTISELECT OPTIONS
================================================================================

Preferred pattern:
Use [title='Option Name'] alone.

Examples:
- Product Code → [title='Product Code']
- Material Code → [title='Material Code']
- Product → [title='Product']
- Price → [title='Price']
- Currency → [title='Currency']

Alternative if data-test-id exists:
[data-test-id='multi-select-entry-CH_MAT'] .MuiCheckbox-root

Rules:
- Use [title='Option Name'] alone.
- Do NOT append .MuiCheckbox-root to [title='Option Name'].
- For multiple options, create one click step per option.
- Never reuse the same selector for different options.

Wrong:
[title='Product Code'] .MuiCheckbox-root

Correct:
[title='Product Code']
"""

    @staticmethod
    def _handsontable_rules_prompt() -> str:
        return """
================================================================================
HANDSONTABLE / SPREADSHEET RULES
================================================================================

Handsontable cells are table cells, not input fields.

Use this two-step pattern:
1. Click the cell.
2. Type into the same cell.

Selector pattern:
tbody tr:nth-child(ROW_NUMBER) td[col-name='COLUMN_NAME']

Column mappings:
- General Rule → RULE_ID
- General Description → DESCR
- Rule State → RULE_STATE
- Icon Scale → ICON_SCALE
- Z_AGE selection → RULE_SEL.Z_AGE.FS
- Z_SALARY formula → RULE_ACT.Z_SALARY.FORMULA
- Z_STATUS formula → RULE_ACT.Z_STATUS.FORMULA

Example:

[
  {
    "action": "click",
    "selector": "tbody tr:nth-child(1) td[col-name='RULE_ID']",
    "description": "Click Rule cell in row 1"
  },
  {
    "action": "type",
    "selector": "tbody tr:nth-child(1) td[col-name='RULE_ID']",
    "value": "Rule1",
    "description": "Type Rule1 in Rule cell"
  }
]

Rules:
- Always click before typing.
- Never use [data-test-id='field-input'] for Handsontable cells.
- Never use input[name='...'] for Handsontable cells.
- Use col-name attributes for column targeting.
"""

    @staticmethod
    def _ag_grid_rules_prompt() -> str:
        return """
================================================================================
AG-GRID ROW FORM RULES
================================================================================

For AG-Grid add/edit row popup forms, use this selector pattern:

Field "X" → [data-test-id='ag-grid-row-form-Z_X']

Examples:
- Age → [data-test-id='ag-grid-row-form-Z_AGE']
- Name → [data-test-id='ag-grid-row-form-Z_NAME']
- Salary → [data-test-id='ag-grid-row-form-Z_SALARY']
- Status → [data-test-id='ag-grid-row-form-Z_STATUS']

Popup dialog buttons:
- Save → button:has-text('Save')
- Cancel → button:has-text('Cancel')

Column headers visible / autosize all columns with headers:
If user asks to make column headers visible or autosize columns:
1. Click column header menu.
2. Click text="Other Size Options".
3. Click text="Autosize All Columns with Headers".

Rules:
- Do not use input[name='age'].
- Do not invent data-test-id values outside expected Z_FIELD patterns.
"""

    # -------------------------------------------------------------------------
    # Special behavior rules
    # -------------------------------------------------------------------------

    @staticmethod
    def _banner_rules_prompt() -> str:
        return """
================================================================================
BANNER AND NOTIFICATION RULES
================================================================================

SAP login info bar / orange banner:
{
  "action": "click_if_present",
  "selector": ".help4-control-infobar button.help4-close",
  "description": "Close info bar if present"
}

Modeling announcement banners:
{
  "action": "click_if_present",
  "selector": "[data-test-id$='-banner-cancel']",
  "description": "Close announcement banner if present"
}

Function layout banner:
{
  "action": "click_if_present",
  "selector": "[data-test-id='function-layout-banner-cancel']",
  "description": "Close function layout banner if present"
}

Python executor banner:
{
  "action": "click_if_present",
  "selector": "[data-test-id='python-executor-version-banner-cancel']",
  "description": "Close Python executor banner if present"
}

Notification icon:
{
  "action": "click",
  "selector": "[data-test-id='notifications-btn']",
  "description": "Open notifications panel"
}

Rules:
- Use click_if_present for optional banners.
- Never use notifications button to close banners.
- Login info bar and modeling banners are different elements.
"""

    @staticmethod
    def _tab_and_long_running_rules_prompt() -> str:
        return """
================================================================================
TAB, POPUP, AND LONG-RUNNING OPERATION RULES
================================================================================

New tab / popup:
If the instruction says:
- opens a new tab
- opens in new tab
- opens popup
- which opens

Use click_new_tab.

Correct:
{
  "action": "click_new_tab",
  "selector": "[data-test-id='manage-data-btn']",
  "description": "Click Manage Data and switch to new tab"
}

Wrong:
[
  {
    "action": "click",
    "selector": "[data-test-id='manage-data-btn']"
  },
  {
    "action": "switch_tab",
    "tab_index": 1
  }
]

click_new_tab already switches to the new tab.

================================================================================
LONG-RUNNING BUTTONS
================================================================================

Use regular click for:
- Activate
- Save and Activate
- Run
- Historize
- Execute
- Simulate

Selectors:
- Activate / Save and Activate → [data-test-id='activate-btn'] or [title='Activate']
- Save → [data-test-id='save-btn'] or [title='Save']
- Run → [data-test-id='run-btn'] or [title='Run']
- Historize → [data-test-id='historize-btn'] or [title='Historize']

Example:
{
  "action": "click",
  "selector": "[data-test-id='activate-btn']",
  "description": "Click Activate button and wait until it completes"
}

Rules:
- Do not use click_new_tab for Activate, Run, Historize, Execute, or Simulate.
- Do not add a separate wait step for long-running buttons unless the user explicitly asks.
- The automation engine will wait for the button to re-enable.

================================================================================
KEYBOARD SHORTCUT PRIORITY
================================================================================

If user says:
- Press Ctrl+C
- Ctrl+C
- keyboard shortcut for copy

Use:
{"action": "press_key_combination", "keys": "Control+C", "description": "Press Ctrl+C"}

If user says:
- Press Ctrl+V
- Ctrl+V
- keyboard shortcut for paste

Use:
{"action": "press_key_combination", "keys": "Control+V", "description": "Press Ctrl+V"}

Do not convert keyboard shortcut instructions into toolbar button clicks.
"""

    # -------------------------------------------------------------------------
    # Mode-specific sections
    # -------------------------------------------------------------------------

    @staticmethod
    def _mode_specific_rules_prompt(mode: str, user_prompt: str) -> str:
        if mode == "prescriptive":
            return """
================================================================================
PRESCRIPTIVE MODE RULES
================================================================================

The user gave exact steps.

Rules:
- Follow the user's steps in order.
- Do not generate extra scenarios.
- Do not create negative/security tests unless explicitly requested.
- If the user gives multiple actions in one sentence, split them into separate steps.
- If the user mentions multiple checkboxes/items, generate one step per item.
- Preserve exact values typed by the user.
- Preserve exact button and field names.
- Do not truncate button names.

Examples:
- "Save and Activate" is not the same as "Save".
- "Submit and Continue" is not the same as "Submit".
"""

        minimal_extra = ""
        if TestGenerationPrompts._is_minimal_user_prompt(user_prompt):
            minimal_extra = """
The user gave a minimal instruction.

Expand into comprehensive QA coverage:
- Positive scenarios
- Negative scenarios
- Boundary scenarios
- Security scenarios
"""

        return f"""
================================================================================
EXPLORATORY MODE RULES
================================================================================

The user gave a general testing goal.

Rules:
- Generate 6 to 10 independent test cases.
- Include positive, negative, boundary, and security tests.
- Each test case must be independently runnable.
- Include setup/navigation in each test case.
- Do not create only one happy-path test.
- Keep each test case focused.

Recommended distribution:
- 2 to 3 positive tests
- 2 to 3 negative tests
- 1 to 2 boundary tests
- 1 to 2 security tests

{minimal_extra}
"""

    @staticmethod
    def _examples_prompt(mode: str) -> str:
        if mode == "prescriptive":
            return """
================================================================================
PRESCRIPTIVE EXAMPLE
================================================================================

User says:
Enter username user@example.com, click Continue, enter password Secret123, click Continue

Correct shape:
{
  "test_cases": [
    {
      "name": "Complete Login",
      "type": "positive",
      "description": "Complete login using provided credentials",
      "steps": [
        {
          "action": "type",
          "selector": "#j_username",
          "value": "user@example.com",
          "description": "Enter username"
        },
        {
          "action": "click",
          "selector": "#logOnFormSubmit",
          "description": "Click Continue"
        },
        {
          "action": "wait_time",
          "timeout": 2000,
          "description": "Wait for password page"
        },
        {
          "action": "type",
          "selector": "#j_password",
          "value": "Secret123",
          "description": "Enter password"
        },
        {
          "action": "click",
          "selector": "#logOnFormSubmit",
          "description": "Submit login"
        }
      ]
    }
  ]
}
"""

        return """
================================================================================
EXPLORATORY EXAMPLE
================================================================================

For a login page, generate multiple independent cases such as:
- Valid Login
- Invalid Password
- Empty Username
- Empty Password
- SQL Injection Attempt
- XSS Payload Attempt

Each case must have its own steps array and setup.
"""

    @staticmethod
    def _final_output_rule_prompt(mode: str) -> str:
        if mode == "prescriptive":
            mode_rule = """
PRESCRIPTIVE MODE:
- Root must be {"test_cases": [...]}
- test_cases must contain exactly ONE object.
"""
        else:
            mode_rule = """
EXPLORATORY MODE:
- Root must be {"test_cases": [...]}
- test_cases must contain 6 to 10 objects.
"""

        return f"""
================================================================================
FINAL OUTPUT RULE — READ LAST
================================================================================

Return ONE valid JSON object only.

Do NOT include:
- Markdown
- Code fences
- Explanations
- Comments
- Text before JSON
- Text after JSON

{mode_rule}

Every step must be an object inside a "steps" array.

Wrong:
{{"action": "click", "selector": "#login"}}

Correct:
{{
  "test_cases": [
    {{
      "name": "Login Successfully",
      "type": "positive",
      "description": "Verify user can log in",
      "steps": [
        {{
          "action": "click",
          "selector": "#login",
          "description": "Click login"
        }}
      ]
    }}
  ]
}}

The response must be parseable by json.loads().
"""

    # -------------------------------------------------------------------------
    # Progressive step prompt
    # -------------------------------------------------------------------------

    @staticmethod
    def create_progressive_step_prompt(
        remaining_instructions: str,
        completed_steps: List[Dict[str, Any]],
        page_elements: Dict[str, Any],
        current_url: str = "",
        current_instruction_index: int = None,
        instruction_list: List[str] = None,
    ) -> str:
        """
        Create a focused prompt for generating the next step only.

        Preferred mode:
        - Uses current_instruction_index + instruction_list.
        - Avoids ambiguity around repeated instructions.

        Legacy mode:
        - Uses remaining_instructions and completed_steps.
        """

        elements_str = TestGenerationPrompts._format_progressive_elements(page_elements)
        context = TestGenerationPrompts._infer_prompt_context(page_elements)

        if instruction_list is not None and current_instruction_index is not None:
            total_instructions = len(instruction_list)

            if current_instruction_index >= total_instructions:
                return "DONE"

            current_instruction = instruction_list[current_instruction_index]
            completed_str = TestGenerationPrompts._format_completed_steps(completed_steps)

            upcoming_context = ""
            if current_instruction_index + 1 < total_instructions:
                upcoming = instruction_list[current_instruction_index + 1:current_instruction_index + 4]
                if upcoming:
                    upcoming_context = "\nUPCOMING INSTRUCTIONS FOR CONTEXT ONLY — DO NOT EXECUTE YET:\n"
                    for i, instr in enumerate(upcoming):
                        upcoming_context += f"{current_instruction_index + 2 + i}. {instr}\n"

            sections = [
                TestGenerationPrompts._progressive_role_prompt(),
                f"""
================================================================================
CURRENT INSTRUCTION
================================================================================

Instruction #{current_instruction_index + 1} of {total_instructions}:

>>> {current_instruction} <<<

Execute this instruction only.
Do not execute upcoming instructions.
""",
                f"""
================================================================================
CURRENT PAGE CONTEXT
================================================================================

Current URL:
{current_url or "unknown"}

Recently completed:
{completed_str}

{upcoming_context}

Available elements:
{elements_str}
""",
                TestGenerationPrompts._progressive_selector_rules_prompt(),
                TestGenerationPrompts._progressive_action_mapping_prompt(),
            ]

            if context.get("has_gojs"):
                sections.append(TestGenerationPrompts._gojs_rules_prompt())

            if context.get("has_dialogs"):
                sections.append(TestGenerationPrompts._dialog_rules_prompt())

            if context.get("has_multiselect"):
                sections.append(TestGenerationPrompts._multiselect_rules_prompt())

            if context.get("has_handsontable"):
                sections.append(TestGenerationPrompts._handsontable_rules_prompt())

            if context.get("has_ag_grid"):
                sections.append(TestGenerationPrompts._ag_grid_rules_prompt())

            sections.append(TestGenerationPrompts._tab_and_long_running_rules_prompt())
            sections.append(TestGenerationPrompts._progressive_final_rule_prompt())

            return "\n\n".join(
                section.strip() for section in sections if section and section.strip()
            )

        # Legacy fallback
        completed_str = TestGenerationPrompts._format_completed_steps(completed_steps)

        return f"""
You are a test step generator.

Convert the NEXT user instruction into executable JSON.

USER'S INSTRUCTIONS:
{remaining_instructions}

ALREADY COMPLETED:
{completed_str}

CURRENT PAGE:
{current_url or "unknown"}

AVAILABLE ELEMENTS:
{elements_str}

Rules:
- Find the first instruction not yet completed.
- Return exactly one JSON step.
- If all done, return {{"action": "DONE"}}.
- Use selectors from AVAILABLE ELEMENTS whenever possible.
- Never invent selectors.
- If no selector exists, use text="Exact Visible Text" fallback.

Return JSON only.
"""

    @staticmethod
    def _progressive_role_prompt() -> str:
        return """
================================================================================
ROLE
================================================================================

You are a test step generator.

Convert the current instruction into executable JSON.

You must generate:
- Exactly one step, OR
- Multiple steps only if one instruction clearly requires multiple atomic actions, OR
- {"action": "SKIP", "reason": "..."} if the instruction is only contextual.

Do not repeat completed steps.
Do not execute future instructions.
"""

    @staticmethod
    def _progressive_selector_rules_prompt() -> str:
        return """
================================================================================
PROGRESSIVE SELECTOR RULES
================================================================================

Use only selectors from AVAILABLE ELEMENTS whenever possible.

Priority:
1. data-test-id
2. id
3. title
4. name
5. text

Never invent selectors.

If no matching selector exists:
- Use text="Exact Visible Text" fallback.
- For multi-step password pages only, input[type='password'] is allowed.

Scraped selectors always win.
Field type is only a tie-breaker.
"""

    @staticmethod
    def _progressive_action_mapping_prompt() -> str:
        return """
================================================================================
ACTION MAPPING
================================================================================

Click:
{"action": "click", "selector": "...", "description": "..."}

Type:
{"action": "type", "selector": "...", "value": "...", "description": "..."}

Optional click:
{"action": "click_if_present", "selector": "...", "description": "..."}

Keyboard:
{"action": "press_key", "key": "Enter", "description": "..."}
{"action": "press_key_combination", "keys": "Control+C", "description": "..."}
{"action": "press_key_combination", "keys": "Control+V", "description": "..."}

New tab:
{"action": "click_new_tab", "selector": "...", "description": "..."}

Wait:
{"action": "wait_time", "timeout": 2000, "description": "..."}
{"action": "wait_for_page_load", "description": "..."}

Skip contextual instruction:
{"action": "SKIP", "reason": "Contextual description, not an executable action"}

Typo handling:
- "Clik" → Click
- "Clck" → Click
- "Double lick" → Double click
- "Doublelick" → Double click
- "Duble click" → Double click
- "Rigth click" → Right click

Do not skip an instruction just because it has a typo.
"""

    @staticmethod
    def _progressive_final_rule_prompt() -> str:
        return """
================================================================================
FINAL RESPONSE RULE
================================================================================

Return JSON only.

Do not include markdown.
Do not include explanation.

Return one JSON object.

Generate the current step now.
"""

    # -------------------------------------------------------------------------
    # Context inference and formatting helpers
    # -------------------------------------------------------------------------

    @staticmethod
    def _infer_prompt_context(page_elements: Dict[str, Any]) -> Dict[str, bool]:
        elements = page_elements.get("elements", {}) if page_elements else {}
        metadata = page_elements.get("_scraping_metadata", {}) if page_elements else {}
        all_text = str(page_elements).lower()

        return {
            "is_sap": (
                metadata.get("login_provider") == "sap"
                or "accounts.sap.com" in all_text
                or "#j_username" in all_text
                or "#j_password" in all_text
            ),
            "has_gojs": (
                "gojs" in all_text
                or "diagram" in all_text
                or "palette" in all_text
                or "canvas" in all_text
            ),
            "has_dialogs": (
                "dialog" in all_text
                or "create-env-dialog" in all_text
                or "create-node-dialog" in all_text
                or "submit-btn" in all_text
                or "inspector" in all_text
            ),
            "has_multiselect": (
                "multi-select" in all_text
                or "multiselect" in all_text
                or "multi-select-dropdown-button" in all_text
            ),
            "has_handsontable": (
                "handsontable" in all_text
                or "hot-table" in all_text
                or "col-name" in all_text
            ),
            "has_ag_grid": (
                "ag-grid" in all_text
                or "ag-grid-row-form" in all_text
                or "ag-header" in all_text
            ),
            "has_banners": (
                "banner" in all_text
                or "infobar" in all_text
                or "help4-control-infobar" in all_text
            ),
        }

    @staticmethod
    def _format_progressive_elements(page_elements: Dict[str, Any]) -> str:
        if not page_elements or not page_elements.get("elements"):
            return "(no elements available)"

        elements = page_elements.get("elements", {})

        parts = []

        inputs = elements.get("inputs", [])
        buttons = elements.get("buttons", [])
        links = elements.get("links", [])
        selects = elements.get("selects", [])
        table_rows = elements.get("tableRows", [])
        clickable_with_title = elements.get("clickableWithTitle", [])
        menu_items = elements.get("menuItems", [])

        visible_inputs = [
            inp for inp in inputs
            if inp.get("type", "text") != "hidden"
        ]

        if visible_inputs:
            parts.append("INPUTS:")
            for inp in visible_inputs[:20]:
                selector = inp.get("selector", "N/A")
                input_type = inp.get("type", "text")
                label = inp.get("label") or inp.get("placeholder") or inp.get("name") or ""
                if label:
                    parts.append(f"- {selector} [{input_type}] -> {label}")
                else:
                    parts.append(f"- {selector} [{input_type}]")

        if buttons:
            parts.append("\nBUTTONS:")
            for btn in buttons[:25]:
                selector = btn.get("selector", "N/A")
                text = btn.get("text") or btn.get("title") or ""
                if text:
                    parts.append(f"- {selector} -> {str(text)[:60]}")
                else:
                    parts.append(f"- {selector}")

        if links:
            parts.append("\nLINKS:")
            for link in links[:15]:
                selector = link.get("selector", "N/A")
                text = link.get("text") or ""
                if text:
                    parts.append(f"- {selector} -> {str(text)[:60]}")
                else:
                    parts.append(f"- {selector}")

        if selects:
            parts.append("\nDROPDOWNS:")
            for sel in selects[:10]:
                selector = sel.get("selector", "N/A")
                name = sel.get("name") or sel.get("label") or ""
                if name:
                    parts.append(f"- {selector} -> {name}")
                else:
                    parts.append(f"- {selector}")

        if table_rows:
            parts.append("\nTABLE ROWS:")
            for row in table_rows[:15]:
                selector = row.get("selector", "N/A")
                text = row.get("title") or row.get("text") or ""
                if text:
                    parts.append(f"- {selector} -> {str(text)[:80]}")
                else:
                    parts.append(f"- {selector}")

        if clickable_with_title:
            parts.append("\nCLICKABLE WITH TITLE:")
            for elem in clickable_with_title[:15]:
                selector = elem.get("selector", "N/A")
                title = elem.get("title") or ""
                if title:
                    parts.append(f"- {selector} -> {title}")
                else:
                    parts.append(f"- {selector}")

        if menu_items:
            parts.append("\nMENU ITEMS:")
            for item in menu_items[:15]:
                selector = item.get("selector", "N/A")
                text = item.get("text") or item.get("title") or ""
                if text:
                    parts.append(f"- {selector} -> {str(text)[:60]}")
                else:
                    parts.append(f"- {selector}")

        return "\n".join(parts) if parts else "(no usable elements found)"

    @staticmethod
    def _format_completed_steps(completed_steps: List[Dict[str, Any]]) -> str:
        if not completed_steps:
            return "(none yet)"

        recent_steps = completed_steps[-5:]
        start_idx = len(completed_steps) - len(recent_steps)

        return "\n".join(
            f"{start_idx + i + 1}. [{step.get('action', '?')}] {step.get('description', 'N/A')}"
            for i, step in enumerate(recent_steps)
        )

    # -------------------------------------------------------------------------
    # Mode detection
    # -------------------------------------------------------------------------

    @staticmethod
    def _detect_generation_mode(prompt: str) -> str:
        """
        Detect whether the user wants:
        - prescriptive: follow exact steps
        - exploratory: generate test scenarios
        """

        if not prompt:
            return "exploratory"

        prompt_lower = prompt.lower().strip()

        prescriptive_patterns = [
            r"\d+\.\s",
            r"^\s*[-*•]\s",
            r"step\s+\d+",
            r"(then|next|after that|and then)",
            r"(^|\n)\s*(click|type|enter|select|open|navigate|go to|press|fill|input|choose|tap|drag|scroll)",
        ]

        prescriptive_score = sum(
            1 for pattern in prescriptive_patterns
            if re.search(pattern, prompt_lower)
        )

        action_verbs = [
            "click",
            "type",
            "enter",
            "select",
            "open",
            "navigate",
            "go to",
            "press",
            "fill",
            "input",
            "choose",
            "tap",
            "drag",
            "scroll",
        ]
        action_count = sum(prompt_lower.count(verb) for verb in action_verbs)

        exploratory_keywords = [
            "test",
            "validate",
            "verify",
            "check",
            "ensure",
            "confirm",
            "scenarios",
            "cases",
            "positive",
            "negative",
            "edge case",
            "boundary",
            "error handling",
            "comprehensive",
            "various",
        ]
        exploratory_score = sum(
            1 for keyword in exploratory_keywords
            if keyword in prompt_lower
        )

        # User gave exact credentials/values to type — usually one scripted flow.
        if re.search(
            r"(username|user\s*name|password|email)\s+(as|is|=|:)\s*\S+",
            prompt_lower,
        ):
            return "prescriptive"

        if action_count >= 2 and prescriptive_score >= 1:
            return "prescriptive"

        if action_count >= 3 and exploratory_score == 0:
            return "prescriptive"

        if exploratory_score >= 2 and action_count < 2:
            return "exploratory"

        lines = [line.strip() for line in prompt.strip().split("\n") if line.strip()]
        if len(lines) >= 2 and action_count >= len(lines) * 0.5:
            return "prescriptive"

        return "exploratory"

    @staticmethod
    def _is_minimal_user_prompt(prompt: str) -> bool:
        """
        True when the user gave a short, vague natural-language goal.
        Examples:
        - test login
        - check page
        - validate form
        """

        if not prompt:
            return True

        stripped = prompt.strip()

        if len(stripped) <= 120:
            return True

        lines = [line.strip() for line in stripped.splitlines() if line.strip()]
        return len(lines) == 1 and len(stripped) <= 220

    # -------------------------------------------------------------------------
    # DOM formatting
    # -------------------------------------------------------------------------

    @staticmethod
    def format_page_elements(page_info: Dict[str, Any]) -> str:
        """
        Format page elements for inclusion in the prompt.

        Uses DOMScraper.format_for_llm if available.
        """

        if not page_info:
            raise ValueError("Cannot format page elements: page_info is None or empty")

        if not page_info.get("elements"):
            raise ValueError("Cannot format page elements: no 'elements' key in page_info")

        try:
            from ...automation.playwright.dom_scraper import DOMScraper

            scraper = DOMScraper()
            formatted = scraper.format_for_llm(page_info)

            if not formatted or len(formatted) < 50:
                raise ValueError(
                    f"DOM scraper returned insufficient data: "
                    f"{len(formatted) if formatted else 0} characters"
                )

            return formatted

        except Exception as exc:
            logger.error(f"Failed to format page elements: {exc}")
            raise

    # -------------------------------------------------------------------------
    # JSON extraction
    # -------------------------------------------------------------------------

    @staticmethod
    def extract_json_from_response(content: str) -> str:
        """
        Extract JSON from LLM response.

        Handles:
        - Raw JSON
        - Markdown code blocks
        - Extra text before/after JSON

        Returns:
            JSON string, or "{}" if extraction fails.
        """

        if not content:
            return "{}"

        content = content.strip()

        # Direct JSON parse first
        try:
            json.loads(content)
            return content
        except Exception:
            pass

        # Markdown JSON block
        code_block_pattern = r"```(?:json)?\s*(.*?)\s*```"
        code_block_matches = re.findall(
            code_block_pattern,
            content,
            flags=re.DOTALL | re.IGNORECASE,
        )

        for block in code_block_matches:
            block = block.strip()
            if TestGenerationPrompts._is_valid_json(block):
                return block

        # Brace-balanced extraction
        extracted = TestGenerationPrompts._extract_first_balanced_json_object(content)
        if extracted and TestGenerationPrompts._is_valid_json(extracted):
            return extracted

        logger.warning(f"Could not extract JSON from LLM response: {content[:200]}...")
        return "{}"

    @staticmethod
    def _extract_first_balanced_json_object(content: str) -> Optional[str]:
        """
        Extract first balanced JSON object from arbitrary text.
        Handles braces inside strings.
        """

        start = content.find("{")
        if start == -1:
            return None

        brace_count = 0
        in_string = False
        escape = False

        for index in range(start, len(content)):
            char = content[index]

            if escape:
                escape = False
                continue

            if char == "\\":
                escape = True
                continue

            if char == '"':
                in_string = not in_string
                continue

            if in_string:
                continue

            if char == "{":
                brace_count += 1

            elif char == "}":
                brace_count -= 1

                if brace_count == 0:
                    return content[start:index + 1]

        return None

    @staticmethod
    def _is_valid_json(json_str: str) -> bool:
        try:
            json.loads(json_str)
            return True
        except (json.JSONDecodeError, ValueError, TypeError):
            return False

    @staticmethod
    def _is_balanced_json(json_str: str) -> bool:
        """
        Backward-compatible alias.
        """
        return TestGenerationPrompts._is_valid_json(json_str)

    # -------------------------------------------------------------------------
    # Optional selector validation helpers
    # -------------------------------------------------------------------------

    @staticmethod
    def collect_available_selectors(page_elements: Dict[str, Any]) -> set:
        """
        Collect selectors from scraped page elements for post-generation validation.
        """

        selectors = set()

        if not page_elements:
            return selectors

        elements = page_elements.get("elements", {})

        for category_items in elements.values():
            if isinstance(category_items, list):
                for item in category_items:
                    if isinstance(item, dict) and item.get("selector"):
                        selectors.add(item["selector"])

        return selectors

    @staticmethod
    def validate_generated_steps(
        test_cases: List[Dict[str, Any]],
        available_selectors: set,
    ) -> List[str]:
        """
        Validate selectors after LLM generation.

        This is optional but recommended.
        """

        errors = []

        allowed_fallback_prefixes = [
            "text=",
            "button >> text=",
            "[role='button'] >> text=",
            '[role="button"] >> text=',
            "div:has-text(",
            "button:has-text(",
            "input[type='password']",
            'input[type="password"]',
            "input[type='email']",
            'input[type="email"]',
        ]

        for case_index, case in enumerate(test_cases or []):
            for step_index, step in enumerate(case.get("steps", [])):
                selector = step.get("selector")

                if not selector:
                    continue

                if selector in available_selectors:
                    continue

                if any(selector.startswith(prefix) for prefix in allowed_fallback_prefixes):
                    continue

                errors.append(
                    f"Invalid selector in test case {case_index + 1}, "
                    f"step {step_index + 1}: {selector}"
                )

        return errors

    @staticmethod
    def create_repair_prompt(
        original_json: str,
        errors: List[str],
        formatted_elements: str,
    ) -> str:
        """
        Create a repair prompt when generated selectors are invalid.
        """

        return f"""
The generated JSON contains invalid selectors.

Errors:
{chr(10).join(errors)}

Available page elements:
{formatted_elements}

Fix the JSON.

Rules:
- Keep the same test case intent.
- Replace invalid selectors with valid selectors from available elements.
- Do not add explanations.
- Return valid JSON only.

Original JSON:
{original_json}
"""

    # -------------------------------------------------------------------------
    # Selenium prompt
    # -------------------------------------------------------------------------

    @staticmethod
    def create_selenium_generation_prompt(
        language: str = "python",
        framework: str = "unittest",
        browser_type: str = "chrome",
    ) -> str:
        """
        Create prompt for Selenium code generation.
        """

        return f"""
You are an expert Selenium test automation engineer.

Generate complete, production-ready {language} Selenium test code using the
{framework} framework for the {browser_type} browser.

Requirements:
1. Include all necessary imports.
2. Add proper setup and teardown methods.
3. Use explicit waits. Avoid implicit waits.
4. Use Page Object pattern when appropriate.
5. Add clear assertion messages.
6. Add reasonable error handling.
7. Add proper browser configuration.
8. Follow {language} best practices.

Generate clean, maintainable code only.
"""