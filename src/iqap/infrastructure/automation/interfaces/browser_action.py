"""
Browser Action Interface

Base interface for all browser automation actions.
This follows the Command pattern - each action is a separate class.
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class ActionResult:
    """
    Result of executing a browser action.
    
    Attributes:
        success: Whether the action succeeded
        message: Success/error message
        data: Additional data (e.g., extracted text, screenshot)
        execution_time_ms: Time taken to execute in milliseconds
    """
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None
    execution_time_ms: int = 0
    
    @classmethod
    def success_result(
        cls, 
        message: str = "Action completed successfully",
        data: Optional[Dict[str, Any]] = None,
        execution_time_ms: int = 0
    ) -> 'ActionResult':
        """Create a successful result."""
        return cls(
            success=True,
            message=message,
            data=data or {},
            execution_time_ms=execution_time_ms
        )
    
    @classmethod
    def failure_result(
        cls,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        execution_time_ms: int = 0
    ) -> 'ActionResult':
        """Create a failure result."""
        return cls(
            success=False,
            message=message,
            data=data or {},
            execution_time_ms=execution_time_ms
        )


class IBrowserAction(ABC):
    """
    Base interface for all browser actions.
    
    Each action (click, type, goto, etc.) implements this interface.
    This allows us to:
    - Test each action independently
    - Add new actions easily
    - Modify actions without affecting others
    - Use polymorphism (treat all actions the same way)
    
    Example:
        class ClickAction(IBrowserAction):
            def execute(self, page, selector, **kwargs):
                page.click(selector)
                return ActionResult.success_result("Clicked element")
    """
    
    @abstractmethod
    def execute(
        self,
        page: Any,  # Playwright Page object
        **kwargs: Any
    ) -> ActionResult:
        """
        Execute the browser action.
        
        Args:
            page: Playwright page object
            **kwargs: Action-specific parameters (selector, value, url, etc.)
            
        Returns:
            ActionResult with success/failure and any extracted data
            
        Raises:
            ActionExecutionException: If action fails
        """
        pass
    
    @abstractmethod
    def validate_parameters(self, **kwargs: Any) -> None:
        """
        Validate that required parameters are provided.
        
        Args:
            **kwargs: Parameters to validate
            
        Raises:
            ValueError: If required parameters are missing or invalid
        """
        pass
    
    def get_action_name(self) -> str:
        """Get human-readable action name."""
        return self.__class__.__name__.replace("Action", "").lower()

