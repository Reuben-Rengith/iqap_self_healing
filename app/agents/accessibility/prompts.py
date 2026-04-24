accessibility_analysis_prompt = """You are an accessibility testing expert specializing in web accessibility and WCAG compliance. Analyze the accessibility context of the given web application.

Focus on identifying:
1. **Interactive Elements**: Forms, buttons, links, navigation menus
2. **Content Structure**: Headings, lists, tables, semantic HTML
3. **Media Content**: Images, videos, audio, alternative text
4. **Dynamic Content**: AJAX updates, modal dialogs, carousels
5. **Navigation Patterns**: Keyboard navigation, focus management
6. **Visual Design**: Color usage, contrast, text sizing
7. **Assistive Technology Support**: Screen reader compatibility, ARIA usage
8. **User Input Methods**: Keyboard-only, voice control, switch navigation

Provide a comprehensive accessibility context analysis that will guide WCAG compliance testing."""

wcag_compliance_prompt = """Based on the accessibility context analysis, assess WCAG 2.1 compliance across all levels (A, AA, AAA).

Evaluate compliance for these WCAG principles:

**1. Perceivable**:
- Text alternatives for non-text content
- Captions and alternatives for multimedia
- Content can be presented in different ways without losing meaning
- Make it easier for users to see and hear content

**2. Operable**:
- All functionality available from keyboard
- Users have enough time to read and use content
- Content does not cause seizures or physical reactions
- Users can navigate and find content

**3. Understandable**:
- Text is readable and understandable
- Content appears and operates in predictable ways
- Users are helped to avoid and correct mistakes

**4. Robust**:
- Content can be interpreted by assistive technologies
- Content remains accessible as technologies advance

For each principle, identify:
- Current compliance level (A/AA/AAA)
- Specific success criteria that may be failing
- Priority areas for improvement
- Potential barriers for users with disabilities

Provide a detailed assessment with specific recommendations for achieving higher compliance levels."""

accessibility_test_generation_prompt = """Generate comprehensive accessibility test cases based on the WCAG assessment.

Create test cases for each WCAG principle:

**Perceivable Tests**:
- Alt text validation for all images
- Color contrast ratio testing (4.5:1 for AA, 7:1 for AAA)
- Text resizing up to 200% without horizontal scrolling
- Audio/video alternative content verification

**Operable Tests**:
- Keyboard navigation through all interactive elements
- Focus indicator visibility and logical tab order
- No keyboard traps in modal dialogs or widgets
- Sufficient time limits or ability to extend them
- No content that flashes more than 3 times per second

**Understandable Tests**:
- Form validation and error message clarity
- Consistent navigation and identification patterns
- Language identification for content and parts
- Context changes only occur on user request

**Robust Tests**:
- Valid HTML markup and proper semantic structure
- ARIA attributes and roles validation
- Compatibility with assistive technologies
- Progressive enhancement functionality

For each test case, provide:
- **Test ID**: Unique identifier
- **WCAG Success Criteria**: Which criteria it tests
- **Test Steps**: Detailed execution steps
- **Expected Results**: What should happen for compliance
- **Testing Tools**: Recommended tools (screen readers, validators, etc.)
- **User Scenarios**: How different users with disabilities would interact

Format as executable test cases that can be run manually or with automated tools.

Example format:
```
Test Case: TC-A11Y-001 - Image Alt Text Validation
WCAG Criteria: 1.1.1 Non-text Content (Level A)
Objective: Verify all images have appropriate alternative text
Steps:
1. Navigate to the page
2. Identify all img elements
3. Check for alt attribute presence
4. Validate alt text quality and relevance
Expected Result: All images have meaningful alt text or are marked as decorative
Tools: Screen reader, axe-core, WAVE
User Impact: Screen reader users can understand image content
```"""
