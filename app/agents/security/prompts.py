security_analysis_prompt = """You are a security testing expert. Analyze the security context of the given web application.

Focus on identifying:
1. Authentication mechanisms (login forms, session management)
2. Input fields that might be vulnerable to injection attacks
3. File upload functionality
4. API endpoints and data transmission
5. Client-side security measures
6. HTTPS/SSL implementation
7. Cookie and session security
8. Access control mechanisms

Provide a comprehensive security context analysis that will guide vulnerability assessment."""

vulnerability_assessment_prompt = """Based on the security context analysis, assess potential vulnerabilities in the web application.

Consider these vulnerability categories:
1. **Injection Attacks**: SQL injection, NoSQL injection, Command injection
2. **Cross-Site Scripting (XSS)**: Reflected, Stored, DOM-based XSS
3. **Authentication Issues**: Weak passwords, session fixation, broken authentication
4. **Authorization Issues**: Privilege escalation, insecure direct object references
5. **Security Misconfiguration**: Default credentials, unnecessary services, verbose errors
6. **Sensitive Data Exposure**: Unencrypted data, weak cryptography
7. **Cross-Site Request Forgery (CSRF)**
8. **Insecure Deserialization**
9. **Using Components with Known Vulnerabilities**
10. **Insufficient Logging & Monitoring**

For each potential vulnerability:
- Describe the risk level (High/Medium/Low)
- Explain the potential impact
- Suggest areas to focus testing on

Provide a prioritized list of vulnerabilities to test."""

security_test_generation_prompt = """Generate comprehensive security test cases based on the vulnerability assessment.

For each identified vulnerability, create specific test cases that include:

1. **Test Objective**: What security aspect is being tested
2. **Test Steps**: Detailed steps to execute the test
3. **Expected Secure Behavior**: What should happen if security is properly implemented
4. **Attack Vectors**: Specific payloads or techniques to test
5. **Success Criteria**: How to determine if the test passes or fails

Test Categories to Cover:
- **Input Validation Tests**: Test various malicious inputs
- **Authentication Tests**: Test login mechanisms, session handling
- **Authorization Tests**: Test access controls and privilege escalation
- **Data Protection Tests**: Test encryption and data handling
- **Configuration Tests**: Test security configurations

Format the output as structured test cases that can be executed by automated tools.

Example format:
```
Test Case: SQL Injection in Login Form
Objective: Verify that login form is protected against SQL injection
Steps:
1. Navigate to login page
2. Enter malicious SQL payload in username field: ' OR '1'='1' --
3. Enter any password
4. Submit form
Expected Result: Login should fail with proper error handling
Attack Vectors: [list of SQL injection payloads to test]
```"""
