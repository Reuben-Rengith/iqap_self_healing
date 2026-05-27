import asyncio
import base64
import logging
import time
import sys
import os
from typing import Optional, Dict, Any, Callable, List
from concurrent.futures import ThreadPoolExecutor
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.edge.options import Options as EdgeOptions
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.firefox import GeckoDriverManager
from webdriver_manager.microsoft import EdgeChromiumDriverManager
from app.core.config import settings
from app.schemas.schemas import TestStepStructured

logger = logging.getLogger("selenium_service")


class SeleniumService:
    """
    Service for executing browser automation with Selenium WebDriver.

    Provides similar functionality to PlaywrightService but using Selenium:
    - Support for Chrome, Firefox, Edge browsers
    - Cross-platform compatibility
    - Action method registry similar to Playwright
    - Screenshot and element inspection capabilities
    """

    def __init__(self, browser_type: str = "chrome"):
        try:
            self.driver: Optional[webdriver.Remote] = None
            self.browser_type = browser_type.lower()
            self.executor = ThreadPoolExecutor(max_workers=1)
            self.wait: Optional[WebDriverWait] = None
            self._captured_screenshot: Optional[str] = None

            logger.debug("Initializing SeleniumService action methods registry...")

            # Action method registry for better organization
            self._action_methods = {
                # Special Selenium actions
                "selenium_code_execution": self._sync_execute_selenium_code,
                # Navigation actions
                "goto": self._sync_execute_goto,
                "reload": self._sync_execute_reload,
                "back": self._sync_execute_back,
                "forward": self._sync_execute_forward,
                # Mouse actions
                "click": self._sync_execute_click,
                "double_click": self._sync_execute_double_click,
                "right_click": self._sync_execute_right_click,
                "hover": self._sync_execute_hover,
                "drag_and_drop": self._sync_execute_drag_and_drop,
                # Keyboard and input actions
                "type": self._sync_execute_type,
                "clear": self._sync_execute_clear,
                "press_key": self._sync_execute_press_key,
                "press_key_combination": self._sync_execute_press_key_combination,
                # Form actions
                "submit_form": self._sync_execute_submit_form,
                "select": self._sync_execute_select,
                "upload_file": self._sync_execute_upload_file,
                # Wait actions
                "wait": self._sync_execute_wait,
                "wait_time": self._sync_execute_wait_time,
                "wait_for_text": self._sync_execute_wait_for_text,
                "wait_for_url": self._sync_execute_wait_for_url,
                # Assertion actions
                "assert": self._sync_execute_assert,
                "assert_url": self._sync_execute_assert_url,
                "assert_text": self._sync_execute_assert_text,
                "assert_attribute": self._sync_execute_assert_attribute,
                # Scroll actions
                "scroll": self._sync_execute_scroll,
                "scroll_by": self._sync_execute_scroll_by,
                # Data extraction actions
                "get_text": self._sync_execute_get_text,
                "get_attribute": self._sync_execute_get_attribute,
                # Debugging actions
                "set_viewport": self._sync_execute_set_viewport,
                "execute_script": self._sync_execute_script,
            }

            logger.debug(f"SeleniumService initialized successfully with {len(self._action_methods)} action methods")

        except Exception as e:
            logger.error(f"Failed to initialize SeleniumService: {e}")
            raise

    def validate_initialization(self) -> bool:
        """Validate that the service is properly initialized"""
        try:
            return self._action_methods is not None and len(self._action_methods) > 0 and self.executor is not None
        except Exception as e:
            logger.error(f"SeleniumService validation failed: {e}")
            return False

    async def _safe_run_in_executor(self, func, *args, **kwargs):
        """Safely run a function in the thread executor"""
        try:
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(self.executor, func, *args, **kwargs)
        except Exception as e:
            logger.error(f"Executor error: {e}")
            raise

    async def initialize(self) -> None:
        """Initialize the WebDriver"""
        await self._safe_run_in_executor(self._sync_initialize)

    def _sync_initialize(self) -> None:
        """Synchronously initialize the WebDriver"""
        try:
            logger.info(f"Initializing {self.browser_type} WebDriver...")

            if self.browser_type == "chrome":
                options = ChromeOptions()
                options.add_argument("--no-sandbox")
                options.add_argument("--disable-dev-shm-usage")
                options.add_argument("--disable-gpu")
                options.add_argument("--disable-web-security")
                options.add_argument("--disable-features=VizDisplayCompositor")
                options.add_argument("--window-size=1280,720")
                if settings.DEBUG:
                    options.add_argument("--headless")  # Run headless in production

                try:
                    # Try to install ChromeDriver with timeout
                    logger.info("Installing/updating ChromeDriver...")
                    service = ChromeService(ChromeDriverManager().install())
                    self.driver = webdriver.Chrome(service=service, options=options)
                    logger.info("ChromeDriver installed and initialized successfully")
                except Exception as driver_error:
                    logger.warning(f"ChromeDriverManager failed (network/SSL issue): {driver_error}")
                    logger.info("Trying system ChromeDriver (PATH)...")
                    # Fallback to system chromedriver
                    try:
                        self.driver = webdriver.Chrome(options=options)
                        logger.info("System ChromeDriver initialized successfully")
                    except Exception as system_error:
                        logger.error(f"System ChromeDriver also failed: {system_error}")

                        # Final fallback: try to find Chrome manually
                        logger.info("Searching for Chrome installation...")
                        chrome_paths = [
                            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                            r"C:\Users\{}\AppData\Local\Google\Chrome\Application\chrome.exe".format(os.environ.get("USERNAME", "")),
                        ]

                        chrome_found = False
                        for chrome_path in chrome_paths:
                            if os.path.exists(chrome_path):
                                logger.info(f"Found Chrome at: {chrome_path}")
                                options.binary_location = chrome_path
                                try:
                                    self.driver = webdriver.Chrome(options=options)
                                    logger.info("Chrome initialized with manual binary path")
                                    chrome_found = True
                                    break
                                except Exception as manual_error:
                                    logger.warning(f"Manual Chrome path failed: {manual_error}")
                                    continue

                        if not chrome_found:
                            raise RuntimeError(
                                "Chrome WebDriver initialization failed. This appears to be a network connectivity issue preventing ChromeDriver download. "
                                "Please ensure:\n"
                                "1. You have internet connectivity\n"
                                "2. Corporate firewall allows access to googlechromelabs.github.io\n"
                                "3. Chrome browser is installed\n"
                                "4. ChromeDriver is available in PATH\n"
                                f"Original error: {system_error}"
                            )

            elif self.browser_type == "firefox":
                options = FirefoxOptions()
                options.add_argument("--width=1280")
                options.add_argument("--height=720")
                if settings.DEBUG:
                    options.add_argument("--headless")

                service = FirefoxService(GeckoDriverManager().install())
                self.driver = webdriver.Firefox(service=service, options=options)

            elif self.browser_type == "edge":
                options = EdgeOptions()
                options.add_argument("--no-sandbox")
                options.add_argument("--disable-dev-shm-usage")
                options.add_argument("--window-size=1280,720")
                if settings.DEBUG:
                    options.add_argument("--headless")

                service = EdgeService(EdgeChromiumDriverManager().install())
                self.driver = webdriver.Edge(service=service, options=options)

            else:
                raise ValueError(f"Unsupported browser type: {self.browser_type}")

            # Set implicit wait and create WebDriverWait instance
            self.driver.implicitly_wait(10)
            self.wait = WebDriverWait(self.driver, settings.BROWSER_TIMEOUT / 1000)

            logger.info(f"{self.browser_type.title()} WebDriver initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize {self.browser_type} WebDriver: {e}")
            raise

    async def cleanup(self) -> None:
        """Clean up resources"""
        await self._safe_run_in_executor(self._sync_cleanup)

    def _sync_cleanup(self) -> None:
        """Synchronously clean up resources"""
        try:
            if self.driver:
                logger.info("Cleaning up Selenium WebDriver...")
                self.driver.quit()
                self.driver = None
                self.wait = None
                logger.info("Selenium WebDriver cleanup completed")
        except Exception as e:
            logger.error(f"Error during Selenium cleanup: {e}")
        finally:
            if self.executor:
                self.executor.shutdown(wait=False)

    async def execute_step(
        self,
        step: TestStepStructured,
        progress_callback: Optional[Callable[[str], None]] = None,
        test_run_id: Optional[int] = None,
        cancellation_check: Optional[Callable[[], bool]] = None,
    ) -> Dict[str, Any]:
        """Execute a single test step (async wrapper)"""
        return await self._safe_run_in_executor(
            self._sync_execute_step,
            step,
            progress_callback,
            test_run_id,
            cancellation_check,
        )

    def _sync_execute_step(
        self,
        step: TestStepStructured,
        progress_callback: Optional[Callable[[str], None]] = None,
        test_run_id: Optional[int] = None,
        cancellation_check: Optional[Callable[[], bool]] = None,
    ) -> Dict[str, Any]:
        """Execute a single test step synchronously"""
        start_time = time.time()
        result = {
            "success": False,
            "error": None,
            "actual_result": None,
            "screenshot": None,
            "execution_time_ms": 0,
        }

        try:
            if not self.driver:
                raise RuntimeError("WebDriver not initialized")

            # Check for cancellation
            if cancellation_check and not cancellation_check():
                raise Exception("Test execution cancelled")

            logger.info(f"Executing Selenium step: {step.action}")

            if progress_callback:
                progress_callback(f"Executing {step.action}: {step.description}")

            # Get the action method
            action_method = self._action_methods.get(step.action)
            if not action_method:
                raise ValueError(f"Unsupported action: {step.action}")

            # Execute the action
            action_method(step)

            # Take screenshot after action
            screenshot_b64 = self._take_screenshot()

            result.update(
                {
                    "success": True,
                    "actual_result": f"Successfully executed {step.action}",
                    "screenshot": screenshot_b64,
                }
            )

            logger.info(f"Selenium step completed: {step.action}")

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Selenium step failed: {step.action} - {error_msg}")

            # Take screenshot on error
            try:
                screenshot_b64 = self._take_screenshot()
                result["screenshot"] = screenshot_b64
            except:
                pass

            result.update(
                {
                    "success": False,
                    "error": error_msg,
                    "actual_result": f"Failed to execute {step.action}: {error_msg}",
                }
            )

        finally:
            execution_time = int((time.time() - start_time) * 1000)
            result["execution_time_ms"] = execution_time

        return result

    def _take_screenshot(self) -> str:
        """Take a screenshot and return as base64"""
        # If we have a captured screenshot from Selenium code execution, use that
        if self._captured_screenshot:
            screenshot = self._captured_screenshot
            self._captured_screenshot = None  # Clear it after use
            return screenshot

        # Otherwise, take screenshot from our own driver
        try:
            if self.driver:
                screenshot_bytes = self.driver.get_screenshot_as_png()
                return base64.b64encode(screenshot_bytes).decode()
        except Exception as e:
            logger.error(f"Failed to take screenshot: {e}")
        return ""

    def _find_element(self, selector: str):
        """Find element using various selector strategies"""
        try:
            # Try different selector strategies
            if selector.startswith("#"):
                return self.driver.find_element(By.ID, selector[1:])
            elif selector.startswith("."):
                return self.driver.find_element(By.CLASS_NAME, selector[1:])
            elif "text=" in selector:
                # Handle text-based selectors (simplified)
                text = selector.split("text=")[1].strip("\"'")
                return self.driver.find_element(By.XPATH, f"//*[contains(text(), '{text}')]")
            elif selector.startswith("//"):
                return self.driver.find_element(By.XPATH, selector)
            else:
                # Try CSS selector
                return self.driver.find_element(By.CSS_SELECTOR, selector)
        except Exception as e:
            logger.error(f"Failed to find element with selector '{selector}': {e}")
            raise

    # Action method implementations
    def _sync_execute_goto(self, step: TestStepStructured) -> None:
        """Navigate to URL"""
        if not step.url:
            raise ValueError("URL is required for goto action")

        logger.info(f"Navigating to {step.url}")
        self.driver.get(step.url)

        # Wait for page to load
        self.wait.until(lambda driver: driver.execute_script("return document.readyState") == "complete")

    def _sync_execute_reload(self, step: TestStepStructured) -> None:
        """Reload the current page"""
        logger.info("Reloading page")
        self.driver.refresh()

    def _sync_execute_back(self, step: TestStepStructured) -> None:
        """Navigate back in browser history"""
        logger.info("Navigating back")
        self.driver.back()

    def _sync_execute_forward(self, step: TestStepStructured) -> None:
        """Navigate forward in browser history"""
        logger.info("Navigating forward")
        self.driver.forward()

    def _sync_execute_click(self, step: TestStepStructured) -> None:
        """Click an element"""
        if not step.selector:
            raise ValueError("Selector is required for click action")

        element = self._find_element(step.selector)
        # Wait for element to be clickable
        self.wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, step.selector)))
        element.click()
        logger.info(f"Clicked element: {step.selector}")

    def _sync_execute_double_click(self, step: TestStepStructured) -> None:
        """Double-click an element"""
        if not step.selector:
            raise ValueError("Selector is required for double_click action")

        element = self._find_element(step.selector)
        ActionChains(self.driver).double_click(element).perform()
        logger.info(f"Double-clicked element: {step.selector}")

    def _sync_execute_right_click(self, step: TestStepStructured) -> None:
        """Right-click an element"""
        if not step.selector:
            raise ValueError("Selector is required for right_click action")

        element = self._find_element(step.selector)
        ActionChains(self.driver).context_click(element).perform()
        logger.info(f"Right-clicked element: {step.selector}")

    def _sync_execute_hover(self, step: TestStepStructured) -> None:
        """Hover over an element"""
        if not step.selector:
            raise ValueError("Selector is required for hover action")

        element = self._find_element(step.selector)
        ActionChains(self.driver).move_to_element(element).perform()
        logger.info(f"Hovered over element: {step.selector}")

    def _sync_execute_drag_and_drop(self, step: TestStepStructured) -> None:
        """Drag and drop from source to target"""
        if not step.selector or not step.value:
            raise ValueError("Both selector and value are required for drag_and_drop action")

        source = self._find_element(step.selector)
        target = self._find_element(step.value)
        ActionChains(self.driver).drag_and_drop(source, target).perform()
        logger.info(f"Dragged from {step.selector} to {step.value}")

    def _sync_execute_type(self, step: TestStepStructured) -> None:
        """Type text into an input field"""
        if not step.selector or not step.value:
            raise ValueError("Both selector and value are required for type action")

        element = self._find_element(step.selector)
        element.send_keys(step.value)
        logger.info(f"Typed '{step.value}' into {step.selector}")

    def _sync_execute_clear(self, step: TestStepStructured) -> None:
        """Clear an input field"""
        if not step.selector:
            raise ValueError("Selector is required for clear action")

        element = self._find_element(step.selector)
        element.clear()
        logger.info(f"Cleared input: {step.selector}")

    def _sync_execute_press_key(self, step: TestStepStructured) -> None:
        """Press a key"""
        key_value = step.key or step.value
        if not step.selector or not key_value:
            raise ValueError("Both selector and key/value are required for press_key action")

        element = self._find_element(step.selector)
        key = getattr(Keys, key_value.upper(), key_value)
        element.send_keys(key)
        logger.info(f"Pressed key '{key_value}' on {step.selector}")

    def _sync_execute_press_key_combination(self, step: TestStepStructured) -> None:
        """Press key combination"""
        combo_value = step.keys or step.value
        if not combo_value:
            raise ValueError("keys/value is required for press_key_combination action")

        # Parse key combination (e.g., "Control+A")
        keys = combo_value.split("+")
        action = ActionChains(self.driver)

        for key in keys:
            key_attr = getattr(Keys, key.upper(), key)
            action = action.key_down(key_attr)

        for key in reversed(keys):
            key_attr = getattr(Keys, key.upper(), key)
            action = action.key_up(key_attr)

        action.perform()
        logger.info(f"Pressed key combination: {step.value}")

    def _sync_execute_submit_form(self, step: TestStepStructured) -> None:
        """Submit a form"""
        if not step.selector:
            raise ValueError("Selector is required for submit_form action")

        element = self._find_element(step.selector)
        element.submit()
        logger.info(f"Submitted form: {step.selector}")

    def _sync_execute_select(self, step: TestStepStructured) -> None:
        """Select option in dropdown"""
        if not step.selector or not step.value:
            raise ValueError("Both selector and value are required for select action")

        element = self._find_element(step.selector)
        select = Select(element)
        select.select_by_visible_text(step.value)
        logger.info(f"Selected '{step.value}' in {step.selector}")

    def _sync_execute_upload_file(self, step: TestStepStructured) -> None:
        """Upload a file"""
        if not step.selector or not step.value:
            raise ValueError("Both selector and value are required for upload_file action")

        element = self._find_element(step.selector)
        element.send_keys(step.value)
        logger.info(f"Uploaded file '{step.value}' to {step.selector}")

    def _sync_execute_wait(self, step: TestStepStructured) -> None:
        """Wait for element to appear"""
        if not step.selector:
            raise ValueError("Selector is required for wait action")

        timeout = step.timeout / 1000 if step.timeout else 10
        wait = WebDriverWait(self.driver, timeout)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, step.selector)))
        logger.info(f"Waited for element: {step.selector}")

    def _sync_execute_wait_time(self, step: TestStepStructured) -> None:
        """Wait for specified time"""
        if not step.timeout:
            raise ValueError("Timeout is required for wait_time action")

        time.sleep(step.timeout / 1000)
        logger.info(f"Waited for {step.timeout}ms")

    def _sync_execute_wait_for_text(self, step: TestStepStructured) -> None:
        """Wait for specific text to appear"""
        if not step.selector or not step.value:
            raise ValueError("Both selector and value are required for wait_for_text action")

        timeout = step.timeout / 1000 if step.timeout else 10
        wait = WebDriverWait(self.driver, timeout)
        wait.until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, step.selector), step.value))
        logger.info(f"Waited for text '{step.value}' in {step.selector}")

    def _sync_execute_wait_for_url(self, step: TestStepStructured) -> None:
        """Wait for URL to contain specific text"""
        if not step.value:
            raise ValueError("Value is required for wait_for_url action")

        timeout = step.timeout / 1000 if step.timeout else 10
        wait = WebDriverWait(self.driver, timeout)
        wait.until(EC.url_contains(step.value))
        logger.info(f"Waited for URL to contain: {step.value}")

    def _sync_execute_assert(self, step: TestStepStructured) -> None:
        """Assert element exists or has specific text"""
        if not step.selector:
            raise ValueError("Selector is required for assert action")

        element = self._find_element(step.selector)
        if step.value:
            actual_text = element.text
            if step.value not in actual_text:
                raise AssertionError(f"Expected text '{step.value}' not found in element. Actual: '{actual_text}'")
        logger.info(f"Assertion passed for: {step.selector}")

    def _sync_execute_assert_url(self, step: TestStepStructured) -> None:
        """Assert current URL contains specific text"""
        if not step.value:
            raise ValueError("Value is required for assert_url action")

        current_url = self.driver.current_url
        if step.value not in current_url:
            raise AssertionError(f"Expected URL to contain '{step.value}'. Actual URL: '{current_url}'")
        logger.info(f"URL assertion passed: {step.value}")

    def _sync_execute_assert_text(self, step: TestStepStructured) -> None:
        """Assert element contains specific text"""
        if not step.selector or not step.value:
            raise ValueError("Both selector and value are required for assert_text action")

        element = self._find_element(step.selector)
        actual_text = element.text
        if step.value not in actual_text:
            raise AssertionError(f"Expected text '{step.value}' not found. Actual: '{actual_text}'")
        logger.info(f"Text assertion passed: {step.value}")

    def _sync_execute_assert_attribute(self, step: TestStepStructured) -> None:
        """Assert element has specific attribute value"""
        if not step.selector or not step.value:
            raise ValueError("Both selector and value are required for assert_attribute action")

        # Parse attribute:value format
        if ":" not in step.value:
            raise ValueError("Value must be in format 'attribute:expected_value'")

        attribute, expected_value = step.value.split(":", 1)
        element = self._find_element(step.selector)
        actual_value = element.get_attribute(attribute)

        if expected_value not in (actual_value or ""):
            raise AssertionError(f"Expected attribute '{attribute}' to contain '{expected_value}'. Actual: '{actual_value}'")
        logger.info(f"Attribute assertion passed: {attribute}={expected_value}")

    def _sync_execute_scroll(self, step: TestStepStructured) -> None:
        """Scroll to element"""
        if not step.selector:
            raise ValueError("Selector is required for scroll action")

        element = self._find_element(step.selector)
        self.driver.execute_script("arguments[0].scrollIntoView();", element)
        logger.info(f"Scrolled to element: {step.selector}")

    def _sync_execute_scroll_by(self, step: TestStepStructured) -> None:
        """Scroll by specific pixels"""
        if not step.value:
            raise ValueError("Value is required for scroll_by action")

        pixels = int(step.value)
        self.driver.execute_script(f"window.scrollBy(0, {pixels});")
        logger.info(f"Scrolled by {pixels} pixels")

    def _sync_execute_get_text(self, step: TestStepStructured) -> str:
        """Get text content from element"""
        if not step.selector:
            raise ValueError("Selector is required for get_text action")

        element = self._find_element(step.selector)
        text = element.text
        logger.info(f"Got text from {step.selector}: {text}")
        return text

    def _sync_execute_get_attribute(self, step: TestStepStructured) -> str:
        """Get attribute value from element"""
        if not step.selector or not step.value:
            raise ValueError("Both selector and value are required for get_attribute action")

        element = self._find_element(step.selector)
        value = element.get_attribute(step.value)
        logger.info(f"Got attribute '{step.value}' from {step.selector}: {value}")
        return value

    def _sync_execute_set_viewport(self, step: TestStepStructured) -> None:
        """Set viewport size"""
        if not step.value:
            raise ValueError("Value is required for set_viewport action")

        if step.value == "mobile":
            width, height = 375, 667
        elif step.value == "tablet":
            width, height = 768, 1024
        elif step.value == "desktop":
            width, height = 1280, 720
        else:
            # Parse custom size like "1920,1080"
            try:
                width, height = map(int, step.value.split(","))
            except:
                raise ValueError("Invalid viewport format. Use 'mobile', 'tablet', 'desktop', or 'width,height'")

        self.driver.set_window_size(width, height)
        logger.info(f"Set viewport to {width}x{height}")

    def _sync_execute_script(self, step: TestStepStructured) -> Any:
        """Execute JavaScript code"""
        if not step.value:
            raise ValueError("Value is required for execute_script action")

        result = self.driver.execute_script(step.value)
        logger.info(f"Executed script: {step.value}")
        return result

    async def inspect_page(self) -> Dict[str, Any]:
        """Inspect the current page and return element information"""
        return await self._safe_run_in_executor(self._sync_inspect_page)

    def _sync_inspect_page(self) -> Dict[str, Any]:
        """Synchronously inspect the current page"""
        try:
            if not self.driver:
                return {"elements": [], "title": "", "url": ""}

            # Get basic page info
            page_info = {"title": self.driver.title, "url": self.driver.current_url, "elements": []}

            # Find interactive elements
            interactive_selectors = ["button", "a", "input", "select", "textarea", "[onclick]", "[role='button']", "[role='link']"]

            elements = []
            for selector in interactive_selectors:
                try:
                    found_elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    for element in found_elements[:10]:  # Limit to 10 per type
                        try:
                            element_info = {"tag": element.tag_name, "text": element.text[:100] if element.text else "", "attributes": {}}

                            # Get common attributes
                            for attr in ["id", "class", "name", "type", "href", "role"]:
                                value = element.get_attribute(attr)
                                if value:
                                    element_info["attributes"][attr] = value

                            elements.append(element_info)
                        except:
                            continue
                except:
                    continue

            page_info["elements"] = elements
            return page_info

        except Exception as e:
            logger.error(f"Failed to inspect page: {e}")
            return {"elements": [], "title": "", "url": ""}

    async def get_current_url(self) -> str:
        """Get the current URL"""
        return await self._safe_run_in_executor(self._sync_get_current_url)

    def _sync_get_current_url(self) -> str:
        """Synchronously get the current URL"""
        if self.driver:
            return self.driver.current_url
        return ""

    def _sync_execute_selenium_code(self, step: TestStepStructured) -> None:
        """Execute generated Selenium test code"""
        import tempfile
        import subprocess
        import sys

        # Extract the Selenium code from the step
        if not step.selenium_code:
            logger.error("No Selenium code found in step data")
            logger.error(f"Step: {step}")
            raise ValueError("No Selenium code found in step data")

        logger.info("EXECUTING GENERATED SELENIUM CODE")
        logger.info("=" * 60)
        logger.info(step.selenium_code)
        logger.info("=" * 60)

        # Create a temporary Python file with the generated code
        # Inject screenshot capture functionality
        modified_code = self._inject_screenshot_capture(step.selenium_code)

        # Log the modified code for debugging
        logger.info("MODIFIED SELENIUM CODE WITH SCREENSHOT INJECTION:")
        logger.info("=" * 60)
        logger.info(modified_code)
        logger.info("=" * 60)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as temp_file:
            temp_file.write(modified_code)
            temp_file_path = temp_file.name

        try:
            # Execute the Python file using subprocess
            logger.info(f"Executing temporary file: {temp_file_path}")

            result = subprocess.run(
                [sys.executable, temp_file_path],
                capture_output=True,
                text=True,
                timeout=300,  # 5 minute timeout
            )

            if result.returncode == 0:
                logger.info("Selenium code executed successfully")
                logger.info(f"Output: {result.stdout}")

                # Extract final screenshot from output
                screenshot_b64 = self._extract_screenshot_from_output(result.stdout)
                if screenshot_b64:
                    logger.info("Final screenshot captured from Selenium execution")
                    # Store the screenshot for the step execution result
                    self._captured_screenshot = screenshot_b64
                else:
                    logger.warning("No screenshot data found in Selenium output")

            else:
                logger.error("Selenium code execution failed")
                logger.error(f"Error output: {result.stderr}")
                raise RuntimeError(f"Selenium code execution failed: {result.stderr}")

        except subprocess.TimeoutExpired:
            logger.error("Selenium code execution timed out")
            raise RuntimeError("Selenium code execution timed out after 5 minutes")
        except Exception as e:
            logger.error(f"Error executing Selenium code: {e}")
            raise
        finally:
            # Clean up temporary file
            try:
                import os

                os.unlink(temp_file_path)
                logger.debug(f"Cleaned up temporary file: {temp_file_path}")
            except Exception as cleanup_error:
                logger.warning(f"Failed to clean up temporary file: {cleanup_error}")

    def _inject_screenshot_capture(self, selenium_code: str) -> str:
        """Inject simple final screenshot capture into Selenium test code"""
        import re

        # Add screenshot capture imports and function at the top
        screenshot_setup = '''
import base64
import tempfile
import os

def capture_final_screenshot(driver):
    """Capture final screenshot and print as base64"""
    try:
        screenshot_bytes = driver.get_screenshot_as_png()
        screenshot_b64 = base64.b64encode(screenshot_bytes).decode()
        print(f"FINAL_SCREENSHOT:{screenshot_b64}")
    except Exception as e:
        print(f"SCREENSHOT_ERROR:{e}")

'''

        # Find the end of imports (look for the last import statement)
        import_pattern = r"^(import\s+\w+|from\s+\w+.*import.*)\s*$"
        lines = selenium_code.split("\n")
        last_import_line = -1

        for i, line in enumerate(lines):
            if re.match(import_pattern, line.strip()):
                last_import_line = i

        # Insert screenshot setup after imports
        if last_import_line >= 0:
            lines.insert(last_import_line + 1, screenshot_setup)
        else:
            # No imports found, add at the beginning
            lines.insert(0, screenshot_setup)

        # Find driver variable name
        driver_var = "driver"
        for line in lines:
            if "webdriver." in line and "=" in line:
                match = re.search(r"(\w+(?:\.\w+)?)\s*=.*webdriver\.", line)
                if match:
                    driver_var = match.group(1)
                    break
            elif "self.driver" in line:
                driver_var = "self.driver"
                break

        # Find driver.quit() calls and add screenshot capture before them
        modified_lines = []
        for line in lines:
            # Check if this line contains driver.quit()
            if "driver.quit()" in line or "self.driver.quit()" in line:
                # Extract the driver variable name
                if "self.driver.quit()" in line:
                    driver_var = "self.driver"
                else:
                    # Try to extract driver variable name
                    match = re.search(r"(\w+)\.quit\(\)", line)
                    driver_var = match.group(1) if match else "driver"

                # Add screenshot capture before quit
                indent = len(line) - len(line.lstrip())
                screenshot_line = " " * indent + f"capture_final_screenshot({driver_var})"
                modified_lines.append(screenshot_line)

            modified_lines.append(line)

        # If no quit() found, add screenshot capture at the end
        if not any("quit()" in line for line in lines):
            # Try to find the driver variable name
            driver_var = "driver"
            for line in lines:
                if "webdriver." in line and "=" in line:
                    match = re.search(r"(\w+)\s*=.*webdriver\.", line)
                    if match:
                        driver_var = match.group(1)
                        break
                elif "self.driver" in line:
                    driver_var = "self.driver"
                    break

            modified_lines.append(f"capture_final_screenshot({driver_var})")

        return "\n".join(modified_lines)

    def _extract_screenshot_from_output(self, output: str) -> str:
        """Extract final screenshot data from subprocess output"""
        import re

        # Look for FINAL_SCREENSHOT: pattern in the output
        match = re.search(r"FINAL_SCREENSHOT:([A-Za-z0-9+/=]+)", output)
        if match:
            return match.group(1)
        return ""
