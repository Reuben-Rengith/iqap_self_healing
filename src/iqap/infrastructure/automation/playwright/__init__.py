"""
Playwright Automation - Modular Action-Based Architecture

This package contains a refactored, enterprise-grade Playwright automation system.

Key Components:
- 38 separate action classes (click, type, goto, etc.)
- Action Factory (creates actions dynamically)
- Browser Driver (manages browser lifecycle)

Usage:
    from infrastructure.automation.playwright import PlaywrightDriver
    
    async with PlaywrightDriver(headless=True) as driver:
        await driver.execute_action("goto", url="https://example.com")
        await driver.execute_action("click", selector="#button")
        screenshot = await driver.take_screenshot()
"""

from .factory import PlaywrightActionFactory
from .driver import PlaywrightDriver

__all__ = ["PlaywrightActionFactory", "PlaywrightDriver"]

