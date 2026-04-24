import re
import ast
import logging
from typing import Dict, List, Any

logger = logging.getLogger(__name__)


class SeleniumTestValidator:
    """Validate uploaded Selenium test files"""

    def __init__(self):
        self.required_imports = {"python": {"unittest": ["unittest", "selenium"], "pytest": ["pytest", "selenium"]}}

    async def validate_test_file(self, content: str, language: str, framework: str) -> Dict[str, Any]:
        """Validate a test file and extract metadata"""

        if language == "python":
            return await self._validate_python_test(content, framework)
        elif language == "java":
            return await self._validate_java_test(content, framework)
        elif language == "csharp":
            return await self._validate_csharp_test(content, framework)
        elif language == "javascript":
            return await self._validate_javascript_test(content, framework)
        else:
            return {"is_valid": False, "errors": [f"Unsupported language: {language}"], "browser_requirements": [], "dependencies": [], "test_methods": []}

    async def _validate_python_test(self, content: str, framework: str) -> Dict[str, Any]:
        """Validate Python Selenium test"""
        errors = []
        browser_requirements = []
        dependencies = []
        test_methods = []

        try:
            # Parse the Python code
            tree = ast.parse(content)

            # Check for required imports
            imports = self._extract_python_imports(tree)
            required_imports = self.required_imports["python"].get(framework, [])

            for required in required_imports:
                if not any(required in imp for imp in imports):
                    errors.append(f"Missing required import: {required}")

            # Check for Selenium WebDriver imports
            selenium_imports = [imp for imp in imports if "selenium" in imp]
            if not selenium_imports:
                errors.append("No Selenium WebDriver imports found")
            else:
                dependencies.append("selenium")

            # Extract browser requirements from imports
            browser_requirements = self._extract_browser_requirements(imports)

            # Extract webdriver-manager dependency
            if any("webdriver_manager" in imp for imp in imports):
                dependencies.append("webdriver-manager")

            # Check for test class structure
            test_classes = self._find_test_classes(tree, framework)
            if not test_classes:
                errors.append(f"No valid {framework} test class found")

            # Extract test methods
            test_methods = self._extract_test_methods(tree, framework)
            if not test_methods:
                errors.append("No test methods found")

            # Check for setUp/tearDown methods (unittest) or fixtures (pytest)
            if framework == "unittest":
                setup_methods = self._find_setup_teardown_methods(tree)
                if not setup_methods.get("setUp"):
                    errors.append("No setUp method found - WebDriver initialization required")
                if not setup_methods.get("tearDown"):
                    errors.append("No tearDown method found - WebDriver cleanup required")

            # Check for WebDriver initialization patterns
            if not self._check_webdriver_initialization(content):
                errors.append("No WebDriver initialization pattern found")

            # Check for WebDriver cleanup patterns
            if not self._check_webdriver_cleanup(content):
                errors.append("No WebDriver cleanup pattern found")

        except SyntaxError as e:
            errors.append(f"Python syntax error: {str(e)}")
        except Exception as e:
            errors.append(f"Validation error: {str(e)}")

        return {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "browser_requirements": browser_requirements or ["chrome"],  # Default to chrome
            "dependencies": list(set(dependencies)),  # Remove duplicates
            "test_methods": test_methods,
        }

    def _extract_python_imports(self, tree: ast.AST) -> List[str]:
        """Extract import statements from Python AST"""
        imports = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.append(node.module)
                    for alias in node.names:
                        imports.append(f"{node.module}.{alias.name}")

        return imports

    def _extract_browser_requirements(self, imports: List[str]) -> List[str]:
        """Extract browser requirements from imports"""
        browsers = []

        browser_mapping = {"chrome": ["chrome", "chromium"], "firefox": ["firefox", "gecko"], "edge": ["edge", "msedge"], "safari": ["safari"]}

        for import_name in imports:
            import_lower = import_name.lower()
            for browser, keywords in browser_mapping.items():
                if any(keyword in import_lower for keyword in keywords):
                    if browser not in browsers:
                        browsers.append(browser)

        return browsers

    def _find_test_classes(self, tree: ast.AST, framework: str) -> List[str]:
        """Find test classes in the AST"""
        test_classes = []

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                if framework == "unittest":
                    # Check if class inherits from unittest.TestCase
                    for base in node.bases:
                        if isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name) and base.value.id == "unittest" and base.attr == "TestCase":
                            test_classes.append(node.name)
                        elif isinstance(base, ast.Name) and base.id == "TestCase":
                            test_classes.append(node.name)
                elif framework == "pytest":
                    # For pytest, any class with test methods is valid
                    has_test_methods = any(method.name.startswith("test_") for method in node.body if isinstance(method, ast.FunctionDef))
                    if has_test_methods:
                        test_classes.append(node.name)

        return test_classes

    def _extract_test_methods(self, tree: ast.AST, framework: str) -> List[str]:
        """Extract test method names from the AST"""
        test_methods = []

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                if node.name.startswith("test_"):
                    test_methods.append(node.name)

        return test_methods

    def _find_setup_teardown_methods(self, tree: ast.AST) -> Dict[str, bool]:
        """Find setUp and tearDown methods in unittest classes"""
        methods = {"setUp": False, "tearDown": False}

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                if node.name == "setUp":
                    methods["setUp"] = True
                elif node.name == "tearDown":
                    methods["tearDown"] = True

        return methods

    def _check_webdriver_initialization(self, content: str) -> bool:
        """Check for WebDriver initialization patterns"""
        patterns = [r"webdriver\.Chrome\(", r"webdriver\.Firefox\(", r"webdriver\.Edge\(", r"webdriver\.Safari\(", r"ChromeDriver\(", r"GeckoDriver\(", r"EdgeDriver\(", r"self\.driver\s*=", r"driver\s*=\s*webdriver\."]

        for pattern in patterns:
            if re.search(pattern, content, re.IGNORECASE):
                return True

        return False

    def _check_webdriver_cleanup(self, content: str) -> bool:
        """Check for WebDriver cleanup patterns"""
        patterns = [r"\.quit\(\)", r"\.close\(\)", r"driver\.quit", r"self\.driver\.quit", r"tearDown"]

        for pattern in patterns:
            if re.search(pattern, content, re.IGNORECASE):
                return True

        return False

    async def _validate_java_test(self, content: str, framework: str) -> Dict[str, Any]:
        """Validate Java Selenium test (basic validation)"""
        errors = []
        browser_requirements = ["chrome"]  # Default
        dependencies = ["selenium-java"]
        test_methods = []

        # Basic Java validation
        if "import org.openqa.selenium" not in content:
            errors.append("Missing Selenium WebDriver import")

        if framework == "junit":
            if "@Test" not in content:
                errors.append("No JUnit @Test annotations found")
        elif framework == "testng":
            if "@Test" not in content:
                errors.append("No TestNG @Test annotations found")

        # Extract test methods (basic regex)
        test_method_pattern = r"@Test.*?public\s+void\s+(\w+)\s*\("
        test_methods = re.findall(test_method_pattern, content, re.DOTALL)

        if not test_methods:
            errors.append("No test methods found")

        return {"is_valid": len(errors) == 0, "errors": errors, "browser_requirements": browser_requirements, "dependencies": dependencies, "test_methods": test_methods}

    async def _validate_csharp_test(self, content: str, framework: str) -> Dict[str, Any]:
        """Validate C# Selenium test (basic validation)"""
        errors = []
        browser_requirements = ["chrome"]  # Default
        dependencies = ["Selenium.WebDriver"]
        test_methods = []

        # Basic C# validation
        if "using OpenQA.Selenium" not in content:
            errors.append("Missing Selenium WebDriver using statement")

        if framework == "nunit":
            if "[Test]" not in content:
                errors.append("No NUnit [Test] attributes found")
        elif framework == "mstest":
            if "[TestMethod]" not in content:
                errors.append("No MSTest [TestMethod] attributes found")

        # Extract test methods (basic regex)
        if framework == "nunit":
            test_method_pattern = r"\[Test\].*?public\s+void\s+(\w+)\s*\("
        else:
            test_method_pattern = r"\[TestMethod\].*?public\s+void\s+(\w+)\s*\("

        test_methods = re.findall(test_method_pattern, content, re.DOTALL)

        if not test_methods:
            errors.append("No test methods found")

        return {"is_valid": len(errors) == 0, "errors": errors, "browser_requirements": browser_requirements, "dependencies": dependencies, "test_methods": test_methods}

    async def _validate_javascript_test(self, content: str, framework: str) -> Dict[str, Any]:
        """Validate JavaScript Selenium test (basic validation)"""
        errors = []
        browser_requirements = ["chrome"]  # Default
        dependencies = ["selenium-webdriver"]
        test_methods = []

        # Basic JavaScript validation
        if "selenium-webdriver" not in content and "require(" in content:
            errors.append("Missing selenium-webdriver require statement")

        if framework == "mocha":
            if "describe(" not in content or "it(" not in content:
                errors.append("No Mocha test structure found (describe/it)")
        elif framework == "jest":
            if "test(" not in content and "it(" not in content:
                errors.append("No Jest test functions found")

        # Extract test descriptions (basic regex)
        if framework == "mocha":
            test_pattern = r"it\s*\(\s*['\"]([^'\"]+)['\"]"
        else:
            test_pattern = r"(?:test|it)\s*\(\s*['\"]([^'\"]+)['\"]"

        test_methods = re.findall(test_pattern, content)

        if not test_methods:
            errors.append("No test cases found")

        return {"is_valid": len(errors) == 0, "errors": errors, "browser_requirements": browser_requirements, "dependencies": dependencies, "test_methods": test_methods}

