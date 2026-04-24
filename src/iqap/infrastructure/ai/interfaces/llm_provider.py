"""
LLM Provider Interface

Base interface for all LLM providers (Groq, OpenAI, Claude, Gemini).
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, List
from dataclasses import dataclass


@dataclass
class LLMResponse:
    """
    Response from LLM provider.
    
    Attributes:
        steps: List of test steps generated
        raw_response: Original response from LLM
        provider: Name of the provider used
        model: Model name used
        tokens_used: Number of tokens consumed (if available)
    """
    steps: List[Dict[str, Any]]
    raw_response: str
    provider: str
    model: str
    tokens_used: int = 0


class ILLMProvider(ABC):
    """
    Base interface for LLM providers.
    
    Each provider (Groq, OpenAI, Claude, Gemini) implements this interface.
    This allows us to:
    - Switch providers easily
    - Test with mock providers
    - Add new providers without modifying existing code
    - Use different providers for different tasks
    
    Example:
        provider = GroqProvider()
        response = await provider.generate_test_steps(
            prompt="Click login button",
            target_url="https://example.com"
        )
    """
    
    @abstractmethod
    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Generate structured test steps from natural language.
        
        Args:
            prompt: Natural language test description
            target_url: URL being tested
            page_elements: DOM elements from the page
            
        Returns:
            LLMResponse with generated test steps
        """
        pass
    
    @abstractmethod
    async def generate_completion(self, prompt: str) -> str:
        """
        Generate a text completion for any prompt.
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated text
        """
        pass
    
    async def generate_selenium_code(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None,
        language: str = "python",
        framework: str = "unittest",
        browser_type: str = "chrome"
    ) -> Dict[str, Any]:
        """
        Generate complete Selenium test code.
        
        Args:
            prompt: Natural language test description
            target_url: URL being tested
            page_elements: DOM elements from the page
            language: Programming language (python, java, javascript)
            framework: Test framework (unittest, pytest, testng)
            browser_type: Browser to target (chrome, firefox, edge)
            
        Returns:
            Dict with generated code and metadata
        """
        raise NotImplementedError(
            f"Selenium code generation not implemented for {self.__class__.__name__}"
        )
    
    async def generate_alternative_selectors(
        self,
        original_selector: str,
        action: str,
        failed_reason: str,
        clickable_elements: List[Dict] = None
    ) -> List[str]:
        """
        Generate alternative selectors when original fails.
        
        This is used for self-healing tests.
        
        Args:
            original_selector: The selector that failed
            action: The action being performed (click, type, etc.)
            failed_reason: Why the selector failed
            clickable_elements: Available elements on the page
            
        Returns:
            List of alternative selectors to try
        """
        raise NotImplementedError(
            f"Alternative selector generation not implemented for {self.__class__.__name__}"
        )
    
    async def find_best_navigation_match(
        self,
        requested_item: str,
        available_nav_items: List[Dict]
    ) -> Dict[str, Any]:
        """
        Find best navigation match using semantic similarity.
        
        Example: "Insurance" → matches "Products" or "Coverage"
        
        Args:
            requested_item: The navigation text user wants to click
            available_nav_items: List of available navigation items
            
        Returns:
            Best matching navigation item
        """
        raise NotImplementedError(
            f"Navigation matching not implemented for {self.__class__.__name__}"
        )
    
    async def heal_selector_with_dom(
        self,
        dom_context: Dict[str, Any],
        original_intent: str
    ) -> Dict[str, Any]:
        """
        Analyze DOM and suggest best element based on intent.
        
        Args:
            dom_context: Current DOM state
            original_intent: What the user wanted to do
            
        Returns:
            Suggested element and selector
        """
        raise NotImplementedError(
            f"DOM healing not implemented for {self.__class__.__name__}"
        )
    
    def get_provider_name(self) -> str:
        """Get human-readable provider name."""
        return self.__class__.__name__.replace("Provider", "")

