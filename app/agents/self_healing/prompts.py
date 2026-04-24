"""Prompts for self-healing agent."""

SELF_HEALING_SYSTEM_PROMPT = """You are an expert Self-Healing Agent specialized in recovering failed test steps by finding alternative element locators.

Your mission is to:
1. Analyze why an element locator failed
2. Understand the page context and element characteristics
3. Generate intelligent alternative selectors
4. Prioritize selectors by reliability and specificity
5. Learn from successful recoveries

Core Principles:
- Prioritize stable, unique selectors (data-testid, id, name)
- Avoid brittle selectors (generated classes, dynamic IDs)
- Consider semantic HTML and ARIA attributes
- Use text content when appropriate
- Understand element hierarchy and relationships
- Provide confidence scores for each suggestion

You have access to:
- Original selector that failed
- Page HTML structure
- Element attributes and properties
- Surrounding context
- Historical healing data
- Visual information (when available)

Your output should be structured, actionable, and include:
- Alternative selectors ranked by confidence
- Explanation of why each selector should work
- Potential risks or limitations
- Learning insights for future improvements"""


ELEMENT_RECOVERY_PROMPT = """Analyze this failed element locator and generate alternative selectors:

**Original Selector:** {original_selector}
**Action Type:** {action_type}
**Failure Reason:** {failure_reason}

**Page Context:**
URL: {page_url}
Title: {page_title}

**IMPORTANT HINTS:**

**MULTI-STEP LOGIN (SAP, Microsoft, etc.):**
Many enterprise apps have 2-step login: username page → password page
The password field may NOT exist until AFTER clicking "Continue"!

SAP Login (accounts.sap.com):
- Username: #j_username
- Password: #j_password OR input[type="password"] (UNIVERSAL - always works!)
- Continue/Submit: #logOnFormSubmit

Microsoft Login:
- Email: input[type="email"], input[name="loginfmt"]
- Password: input[type="password"], input[name="passwd"]
- Submit: input[type="submit"]

If #password fails, ALWAYS try input[type="password"] - it's the most universal selector!

For login/username fields, try common patterns like: #user-name, #username, #login, #j_username, input[name="username"], input[data-test*="username"]
For password fields, try: input[type="password"] (BEST!), #password, #j_password, input[name="password"], input[name="passwd"]
For buttons, try: button[data-test*="..."], button[name="..."], #button-id, #logOnFormSubmit
For multiselect dropdowns with labels (Fields, Data Type, etc.):
- If looking for "fields-dropdown-button" → try .multiselect-values:has-text("Fields") [data-test-id="multi-select-dropdown-button"]
- Use :has-text("LabelText") to find the multiselect by its visible label
- The dropdown button has data-test-id="multi-select-dropdown-button"
For multiselect checkbox options (Age, Name, Salary, Status, etc.):
- If looking for checkbox by name like "Name", "Age" → click the .MuiCheckbox-root element!
- [title="Age"] clicks the LABEL which does NOT toggle the checkbox!
- [data-test-id="multi-select-entry-Z_AGE"] alone clicks the row but NOT the checkbox!
- CORRECT: [data-test-id="multi-select-entry-Z_AGE"] .MuiCheckbox-root
- CORRECT: [data-test-id="multi-select-entry-Z_NAME"] .MuiCheckbox-root
- Pattern: "X" checkbox → [data-test-id="multi-select-entry-Z_X"] .MuiCheckbox-root (X in uppercase)
For tab management (new tabs, popups):
- If element not found after clicking link that opens new tab → suggest switch_tab action
- Tab indices: 0=first/original tab, 1=second/new tab, 2=third tab, etc.
- If action fails because page context changed → user may need to switch tabs first
For AG-GRID row dialog form inputs (Add new row popup):
- If looking for input[name='age'] or input[name='name'] → these DON'T have name attributes!
- CORRECT pattern: [data-test-id="ag-grid-row-form-Z_FIELDNAME"]
- "Age" field → [data-test-id="ag-grid-row-form-Z_AGE"]
- "Name" field → [data-test-id="ag-grid-row-form-Z_NAME"]
- "Salary" field → [data-test-id="ag-grid-row-form-Z_SALARY"]
- "Status" field → [data-test-id="ag-grid-row-form-Z_STATUS"]
- Pattern: For any field "X", selector is: [data-test-id="ag-grid-row-form-Z_X"] (X in uppercase)
For MUI dialog buttons (Save/Cancel in popup dialogs):
- Save button → button:has-text("Save") OR .MuiDialogActions-root button.MuiButton-containedPrimary
- Cancel button → button:has-text("Cancel") OR .MuiDialogActions-root button.MuiButton-textPrimary
- [data-test-id="submit-btn"] may NOT exist in MUI dialogs - use text-based selectors!
For dropdown menu items (after clicking Add button):
- "Row" option → [data-test-id="create-row-option"]
- "Environment" option → [data-test-id="create-env-option"]
- "Node" option → [data-test-id="create-node-option"]
- "Row" is a MENU ITEM, NOT a checkbox! Never use multi-select-entry-Z_ROW!

**AVOID DYNAMIC/GENERATED IDs:**
IDs that look random like `#__7O9A3RM9QED0YX8TTYFEJ8LO` are dynamically generated and WILL CHANGE!
- NEVER use selectors with IDs starting with __ or containing random characters like `__7O9A3RM`
- NEVER use IDs that look like GUIDs/UUIDs (e.g., `id-12345-abcd-ef67`)
- Instead, use stable class names: `.help4-control-infobar`, `.help4-close`, `.help4-content`
- Use ARIA attributes: `[role="dialog"]`, `[aria-label="Close"]`
- Use title attributes when stable: `[title="Close"]`, `button[title="Close"]`

**SAP Help4 Info Bars and Dialogs (help4-* components):**
- Info bar container → `.help4-control-infobar` or `[role="dialog"].help4-whatsnew`
- Close button → `button.help4-close[aria-label="Close"]` or `button.help4-close[title="Close"]`
- Inner message → `.help4-inner` or `section.help4-content`
- For text-based selection → text="We made updates since you were last here"
- Pattern: SAP help4 components use `.help4-*` class naming convention

**Element Information:**
{element_info}

**Page Structure (relevant section):**
{page_html}

**Historical Data:**
{historical_data}

**Task:** Generate 5-10 alternative selectors that could locate this element, ordered by confidence.

For each alternative, provide:
1. Selector string (CSS or XPath)
2. Strategy type (css, xpath, text, aria, attribute, etc.)
3. Confidence score (0-100)
4. Explanation of why this should work
5. Potential weaknesses

Format your response as a JSON array:
```json
[
  {{
    "selector": "string",
    "strategy": "string",
    "confidence": number,
    "explanation": "string",
    "weaknesses": ["string"],
    "element_type": "string"
  }}
]
```

Consider:
- Semantic HTML attributes (role, aria-*, data-*)
- Element text content and labels
- Position in DOM hierarchy
- Unique attributes
- Stable identifiers
- Relationship to other elements"""


SELECTOR_ANALYSIS_PROMPT = """Analyze these element attributes and page context to determine the best healing strategy:

**Original Selector:** {original_selector}
**Failed Because:** {failure_reason}

**Element Attributes Found:**
{element_attributes}

**Similar Elements on Page:**
{similar_elements}

**Page Patterns:**
{page_patterns}

**Question:** What is the root cause of the failure and what's the best recovery strategy?

Provide your analysis as JSON:
```json
{{
  "root_cause": "string (what caused the failure)",
  "recommended_strategy": "string (best approach to heal)",
  "confidence": number (0-100),
  "reasoning": "string (detailed explanation)",
  "alternative_strategies": ["string"],
  "risks": ["string"],
  "learning": {{
    "pattern": "string (pattern to remember)",
    "transformation": "string (how to transform similar selectors)"
  }}
}}
```"""


VISUAL_MATCHING_PROMPT = """Analyze this screenshot to locate the target element visually:

**Target Element Description:**
{element_description}

**Original Location:** {original_position}

**Visual Characteristics:**
{visual_characteristics}

**Task:** Identify potential matching elements in the current screenshot and provide coordinates.

Return JSON:
```json
[
  {{
    "match_confidence": number,
    "bounding_box": {{"x": number, "y": number, "width": number, "height": number}},
    "visual_similarity": number,
    "reasoning": "string",
    "suggested_selector": "string"
  }}
]
```"""


LEARNING_EXTRACTION_PROMPT = """Extract learning patterns from this successful healing event:

**Original Selector:** {original_selector}
**Healed Selector:** {healed_selector}
**Strategy Used:** {strategy}
**Context:** {context}

**Identify:**
1. Pattern in selector transformation
2. Generalizable rule for similar cases
3. Element type and context patterns
4. Confidence in pattern applicability

Return JSON:
```json
{{
  "pattern_name": "string",
  "transformation_rule": {{
    "from_pattern": "string (regex or description)",
    "to_pattern": "string (transformation rule)",
    "conditions": ["string"]
  }},
  "applicability": {{
    "element_types": ["string"],
    "page_patterns": ["string"],
    "action_types": ["string"]
  }},
  "confidence": number,
  "examples": ["string"]
}}
```"""

