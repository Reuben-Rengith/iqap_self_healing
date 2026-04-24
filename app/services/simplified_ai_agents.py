"""
Simplified AI Agents - Works with ANY LLM Provider
This approach reduces API calls from 25-35 to just 2-3 calls
"""

import logging
from typing import List, Dict, Any
from .llm_providers import get_llm_provider
from ..schemas.schemas import TestStepStructured

logger = logging.getLogger(__name__)

class SimplifiedAIAgents:
    """
    Simplified AI agents that work reliably with any LLM provider
    - Reduces API calls from 25-35 to 2-3
    - No complex function calling
    - No recursive loops
    - Works with Groq, OpenAI, Claude, Gemini
    """
    
    def __init__(self):
        self.llm_provider = get_llm_provider()
        # If it's the MultiAgentOrchestrator, get the underlying LLM provider
        if hasattr(self.llm_provider, 'workflow_strategies'):
            # This is the MultiAgentOrchestrator, get the actual LLM provider
            self.llm_provider = self.llm_provider.llm_provider
    
    async def generate_test_steps(
        self, 
        prompt: str, 
        target_url: str, 
        page_elements: Dict = None,
        workflow_strategy: str = "basic"
    ) -> List[TestStepStructured]:
        """
        Generate test steps with minimal API calls
        """
        try:
            logger.info(f"Simplified AI Agents: Generating test steps")
            logger.info(f"Prompt: {prompt}")
            logger.info(f"Target URL: {target_url}")
            logger.info(f"Strategy: {workflow_strategy}")
            
            # Step 1: Single comprehensive prompt (1 API call)
            test_steps_text = await self._generate_comprehensive_test_steps(
                prompt, target_url, page_elements, workflow_strategy
            )
            
            # Step 2: Parse the response (no API call)
            test_steps = self._parse_test_steps(test_steps_text)
            
            logger.info(f"Generated {len(test_steps)} test steps with 1 API call")
            return test_steps
            
        except Exception as e:
            logger.error(f"Simplified AI Agents failed: {e}")
            # Fallback: Generate basic steps (1 more API call)
            return await self._generate_fallback_steps(prompt, target_url)
    
    async def _generate_comprehensive_test_steps(
        self, 
        prompt: str, 
        target_url: str, 
        page_elements: Dict,
        workflow_strategy: str
    ) -> str:
        """
        Single comprehensive prompt that handles everything
        This replaces 25-35 API calls with just 1 call
        """
        
        # Build comprehensive prompt based on strategy
        if workflow_strategy == "security_focused":
            system_prompt = """You are a security testing expert. Generate comprehensive security test steps for the given application.

Focus on:
- Authentication security (login bypass, weak passwords)
- Input validation (SQL injection, XSS)
- Authorization (privilege escalation)
- Session management
- Data protection

Generate 8-12 test steps that cover these security aspects."""
            
        elif workflow_strategy == "performance_focused":
            system_prompt = """You are a performance testing expert. Generate performance test steps for the given application.

Focus on:
- Page load times
- Resource optimization
- Network performance
- User experience metrics
- Scalability testing

Generate 6-10 test steps that measure performance."""
            
        elif workflow_strategy == "accessibility_focused":
            system_prompt = """You are an accessibility testing expert. Generate accessibility test steps for the given application.

Focus on:
- WCAG compliance
- Screen reader compatibility
- Keyboard navigation
- Color contrast
- Alternative text

Generate 6-10 test steps that test accessibility."""
            
        else:  # basic
            system_prompt = """You are a test automation expert. Generate comprehensive test steps organized by MULTIPLE test case scenarios for the given application.

CRITICAL REQUIREMENT: Each test case MUST be COMPLETELY INDEPENDENT and SELF-CONTAINED!
Every test case must:
- Start from the beginning (navigate to URL, perform login if required)
- NOT depend on any other test case's state
- Be executable in ANY order
- Clean up after itself if needed

IMPORTANT: Generate at least 6-10 different test case groups covering:
1. POSITIVE scenarios (2-3 tests): Valid inputs, happy path flows, successful operations
2. NEGATIVE scenarios (2-3 tests): Invalid credentials, wrong inputs, missing required fields
3. BOUNDARY scenarios (1-2 tests): Empty fields, maximum length inputs, special characters, edge cases
4. SECURITY scenarios (2-3 tests): SQL injection, XSS, authentication bypass, CSRF, session handling

Each test case group should:
- Have a clear, descriptive name
- Be marked as positive, negative, boundary, or security
- Contain ALL necessary setup steps (including login if required)
- Contain 3-8 test steps (including setup)
- Test a specific scenario thoroughly
- Be completely independent from other test cases

Example groups for login testing (MUST INCLUDE SECURITY TESTS):
POSITIVE:
- "Valid Login Test" (positive)
- "Remember Me Login" (positive)

NEGATIVE:
- "Invalid Username Test" (negative)
- "Invalid Password Test" (negative)
- "Locked Account Test" (negative)

BOUNDARY:
- "Empty Credentials Test" (boundary)
- "Maximum Length Password" (boundary)

SECURITY (MUST INCLUDE):
- "SQL Injection Login Bypass" (security) - Test with ' OR '1'='1' --, admin'--, etc.
- "XSS in Login Fields" (security) - Test with <script>alert('XSS')</script>
- "Session Fixation Test" (security) - Test session handling after login
- "CSRF Token Validation" (security) - Test if CSRF protection is present

INDEPENDENCE EXAMPLE:
WRONG: "Add to Cart Test" starting with "Click Add to Cart" (assumes logged in)
CORRECT: "Add to Cart Test" starting with "Navigate to URL → Login → Navigate to Product → Add to Cart"

Each test must be runnable standalone!

SECURITY TEST PAYLOADS TO USE:
- SQL Injection: ' OR '1'='1' --, admin'--, '; DROP TABLE users--
- XSS: <script>alert('XSS')</script>, <img src=x onerror=alert('XSS')>
- Path Traversal: ../../etc/passwd
- Command Injection: ; ls -la, && cat /etc/passwd"""
        
        # Add page elements context if available
        elements_context = ""
        if page_elements and page_elements.get('elements'):
            elements_context = f"\n\nAvailable page elements:\n"
            for i, element in enumerate(page_elements['elements'][:10]):  # Limit to first 10
                elements_context += f"- {element.get('tag', 'unknown')}: {element.get('text', '')[:50]}\n"
        
        # Single comprehensive prompt
        user_prompt = f"""Target URL: {target_url}
User Request: {prompt}
{elements_context}

CRITICAL: You MUST generate at least 6-10 DIFFERENT test case groups (scenarios). 
Each group should test a DIFFERENT scenario (positive, negative, boundary, or security).
MUST INCLUDE SECURITY TEST CASES (SQL injection, XSS, etc.).

Generate test steps organized by test scenarios in this exact format:

TEST CASE GROUP: [Scenario Name - e.g., "Valid Login Test", "SQL Injection Test", "XSS Test"]
TEST CASE TYPE: [positive|negative|boundary|security]

Step 1: [Action] - [Description]
- Action: [goto|click|type|assert|wait]
- Selector: [specific selector for the element]
- Value: [input value or expected result]
- Description: [what this step does]
- Test Case Group: [Same as above]
- Test Case Type: [positive|negative|boundary|security]

Step 2: [Action] - [Description]
- Action: [goto|click|type|assert|wait]
- Selector: [specific selector for the element]
- Value: [input value or expected result]
- Description: [what this step does]
- Test Case Group: [Same as above]
- Test Case Type: [positive|negative|boundary|security]

TEST CASE GROUP: [Next Scenario Name]
TEST CASE TYPE: [positive|negative|boundary|security]

[Continue with steps for next scenario...]

Example for login form testing (YOU MUST GENERATE SIMILAR GROUPS):

TEST CASE GROUP: Valid Login Test
TEST CASE TYPE: positive

Step 1: Navigate to login page
- Action: goto
- Selector: {target_url}
- Description: Open the login page
- Test Case Group: Valid Login Test
- Test Case Type: positive

Step 2: Enter valid username
- Action: type
- Selector: #username
- Value: standard_user
- Description: Enter a valid username
- Test Case Group: Valid Login Test
- Test Case Type: positive

Step 3: Enter valid password
- Action: type
- Selector: #password
- Value: secret_sauce
- Description: Enter a valid password
- Test Case Group: Valid Login Test
- Test Case Type: positive

Step 4: Click login button
- Action: click
- Selector: #login-button
- Description: Submit the login form
- Test Case Group: Valid Login Test
- Test Case Type: positive

Step 5: Verify successful login
- Action: assert
- Selector: .inventory_container
- Description: Verify user is logged in
- Test Case Group: Valid Login Test
- Test Case Type: positive

TEST CASE GROUP: Invalid Username Test
TEST CASE TYPE: negative

Step 6: Navigate to login page
- Action: goto
- Selector: {target_url}
- Description: Open the login page
- Test Case Group: Invalid Username Test
- Test Case Type: negative

Step 7: Enter invalid username
- Action: type
- Selector: #username
- Value: invalid_user
- Description: Enter an invalid username
- Test Case Group: Invalid Username Test
- Test Case Type: negative

Step 8: Enter valid password
- Action: type
- Selector: #password
- Value: secret_sauce
- Description: Enter password
- Test Case Group: Invalid Username Test
- Test Case Type: negative

Step 9: Click login button
- Action: click
- Selector: #login-button
- Description: Submit the login form
- Test Case Group: Invalid Username Test
- Test Case Type: negative

Step 10: Verify error message
- Action: assert
- Selector: .error-message-container
- Value: Epic sadface: Username and password do not match
- Description: Verify error is displayed
- Test Case Group: Invalid Username Test
- Test Case Type: negative

TEST CASE GROUP: SQL Injection Login Bypass
TEST CASE TYPE: security

Step 11: Navigate to login page
- Action: goto
- Selector: {target_url}
- Description: Open the login page
- Test Case Group: SQL Injection Login Bypass
- Test Case Type: security

Step 12: Enter SQL injection payload in username
- Action: type
- Selector: #username
- Value: ' OR '1'='1' --
- Description: Enter SQL injection payload
- Test Case Group: SQL Injection Login Bypass
- Test Case Type: security

Step 13: Enter any password
- Action: type
- Selector: #password
- Value: password
- Description: Enter password
- Test Case Group: SQL Injection Login Bypass
- Test Case Type: security

Step 14: Click login button
- Action: click
- Selector: #login-button
- Description: Submit the login form
- Test Case Group: SQL Injection Login Bypass
- Test Case Type: security

Step 15: Verify proper error handling (should NOT bypass login)
- Action: assert
- Selector: .error-message-container
- Description: Verify SQL injection is blocked and error is shown
- Test Case Group: SQL Injection Login Bypass
- Test Case Type: security

TEST CASE GROUP: Add to Cart After Login Test
TEST CASE TYPE: positive

Step 16: Navigate to login page (INDEPENDENT START)
- Action: goto
- Selector: {target_url}
- Description: Open the login page
- Test Case Group: Add to Cart After Login Test
- Test Case Type: positive

Step 12: Enter valid username (LOGIN SETUP)
- Action: type
- Selector: #username
- Value: standard_user
- Description: Enter valid username
- Test Case Group: Add to Cart After Login Test
- Test Case Type: positive

Step 13: Enter valid password (LOGIN SETUP)
- Action: type
- Selector: #password
- Value: secret_sauce
- Description: Enter valid password
- Test Case Group: Add to Cart After Login Test
- Test Case Type: positive

Step 14: Click login button (LOGIN SETUP)
- Action: click
- Selector: #login-button
- Description: Submit login
- Test Case Group: Add to Cart After Login Test
- Test Case Type: positive

Step 15: Add item to cart (ACTUAL TEST)
- Action: click
- Selector: #add-to-cart-sauce-labs-backpack
- Description: Add Sauce Labs Backpack to cart
- Test Case Group: Add to Cart After Login Test
- Test Case Type: positive

Step 16: Verify cart badge updated
- Action: assert
- Selector: .shopping_cart_badge
- Value: 1
- Description: Verify cart shows 1 item
- Test Case Group: Add to Cart After Login Test
- Test Case Type: positive

TEST CASE GROUP: Invalid Password Test
TEST CASE TYPE: negative

Step 17: Navigate to login page
- Action: goto
- Selector: {target_url}
- Description: Open the login page
- Test Case Group: Invalid Password Test
- Test Case Type: negative

Step 18: Enter valid username
- Action: type
- Selector: #username
- Value: standard_user
- Description: Enter valid username
- Test Case Group: Invalid Password Test
- Test Case Type: negative

Step 19: Enter invalid password
- Action: type
- Selector: #password
- Value: wrong_password
- Description: Enter an invalid password
- Test Case Group: Invalid Password Test
- Test Case Type: negative

Step 20: Click login button
- Action: click
- Selector: #login-button
- Description: Submit the login form
- Test Case Group: Invalid Password Test
- Test Case Type: negative

Step 21: Verify error message
- Action: assert
- Selector: .error-message-container
- Value: Epic sadface: Username and password do not match
- Description: Verify error is displayed
- Test Case Group: Invalid Password Test
- Test Case Type: negative

TEST CASE GROUP: Empty Credentials Test
TEST CASE TYPE: boundary

Step 22: Navigate to login page
- Action: goto
- Selector: {target_url}
- Description: Open the login page
- Test Case Group: Empty Credentials Test
- Test Case Type: boundary

Step 23: Click login button without entering credentials
- Action: click
- Selector: #login-button
- Description: Try to login with empty fields
- Test Case Group: Empty Credentials Test
- Test Case Type: boundary

Step 24: Verify error message
- Action: assert
- Selector: .error-message-container
- Value: Epic sadface: Username is required
- Description: Verify error is displayed
- Test Case Group: Empty Credentials Test
- Test Case Type: boundary

YOU MUST GENERATE AT LEAST 4-6 GROUPS LIKE THE EXAMPLES ABOVE!

Make sure to:
1. Each test case group is COMPLETELY INDEPENDENT (can run standalone in any order)
2. Each test case includes ALL necessary setup (login, navigation, etc.)
3. Group related steps by test scenario
4. Include both positive and negative test cases
5. Use descriptive group names that clearly identify the scenario
6. Mark each group as positive, negative, or boundary test
7. Cover the user's specific requirements
8. Make steps executable and specific
9. NEVER assume state from previous test cases
10. Each test starts fresh from the target URL"""
        
        # Single API call
        full_prompt = f"{system_prompt}\n\n{user_prompt}"
        response = await self.llm_provider.generate_completion(full_prompt)
        
        return response
    
    def _parse_test_steps(self, test_steps_text: str) -> List[TestStepStructured]:
        """
        Parse the generated text into structured test steps
        No API calls needed - just text parsing
        """
        logger.info(f"Parsing test steps from response (first 500 chars): {test_steps_text[:500]}...")
        
        steps = []
        lines = test_steps_text.split('\n')
        
        current_step = {}
        step_number = 1
        current_test_case_group = None
        current_test_case_type = None
        group_step_counters = {}  # Track step numbers per group
        
        for line in lines:
            line = line.strip()
            # Remove markdown formatting
            line_clean = line.replace('**', '').strip()
            
            # Check for test case group header
            if line_clean.startswith('TEST CASE GROUP:'):
                current_test_case_group = line_clean.split(':', 1)[1].strip()
                logger.info(f" Found test case group: {current_test_case_group}")
                # Initialize counter for this group
                if current_test_case_group not in group_step_counters:
                    group_step_counters[current_test_case_group] = 0
                continue
            
            # Check for test case type header
            if line_clean.startswith('TEST CASE TYPE:'):
                current_test_case_type = line_clean.split(':', 1)[1].strip()
                logger.info(f"Found test case type: {current_test_case_type}")
                continue
            
            if line.startswith(f'Step {step_number}:') or line.startswith(f'**Step {step_number}:'):
                # Save previous step if exists
                if current_step:
                    steps.append(TestStepStructured(**current_step))
                
                # Increment step counter for current group
                if current_test_case_group:
                    group_step_counters[current_test_case_group] += 1
                
                # Start new step
                # Extract description from the step line
                description = line.split(':', 1)[1].strip() if ':' in line else line
                # Remove markdown formatting
                description = description.replace('**', '').strip()
                
                current_step = {
                    'action': 'goto',  # default
                    'description': description,
                    'selector': None,
                    'value': None,
                    'url': None,
                    'test_case_group': current_test_case_group,
                    'test_case_type': current_test_case_type
                }
                step_number += 1
                
            elif line.startswith('- Action:'):
                current_step['action'] = line.split(':', 1)[1].strip()
            elif line.startswith('- URL/Selector:') or line.startswith('- Selector:'):
                value = line.split(':', 1)[1].strip()
                # If it looks like a URL, put it in url field, otherwise selector
                if value.startswith('http'):
                    current_step['url'] = value
                    # For goto actions, also set selector to the URL
                    if current_step.get('action') == 'goto':
                        current_step['selector'] = value
                else:
                    current_step['selector'] = value
            elif line.startswith('- Value:'):
                current_step['value'] = line.split(':', 1)[1].strip()
            elif line.startswith('- Description:'):
                # Update the description with more details
                current_step['description'] = line.split(':', 1)[1].strip()
            elif line.startswith('- Test Case Group:'):
                # Override with step-specific group if provided
                current_step['test_case_group'] = line.split(':', 1)[1].strip()
            elif line.startswith('- Test Case Type:'):
                # Override with step-specific type if provided
                current_step['test_case_type'] = line.split(':', 1)[1].strip()
        
        # Add the last step
        if current_step:
            steps.append(TestStepStructured(**current_step))
        
        logger.info(f"Parsed {len(steps)} test steps from response")
        return steps
    
    async def _generate_fallback_steps(self, prompt: str, target_url: str) -> List[TestStepStructured]:
        """
        Fallback method if main generation fails
        Just 1 more API call for basic steps
        """
        logger.info("Using fallback method - generating basic test steps")
        
        fallback_prompt = f"""Generate 3-5 basic test steps for: {prompt}
Target URL: {target_url}

Format each step as:
Step X: [action] - [description]
- Action: [goto|click|type|assert]
- Selector: [element selector]
- Value: [input value]
- Description: [what it does]"""
        
        try:
            full_prompt = f"Generate simple, executable test steps.\n\n{fallback_prompt}"
            response = await self.llm_provider.generate_completion(full_prompt)
            
            return self._parse_test_steps(response)
            
        except Exception as e:
            logger.error(f"Fallback also failed: {e}")
            # Ultimate fallback: return basic navigation steps
            return [
                TestStepStructured(
                    step_number=1,
                    action="goto",
                    url=target_url,
                    description=f"Navigate to {target_url}",
                    selector="",
                    value="",
                    expected_result="Page loads successfully"
                )
            ]
