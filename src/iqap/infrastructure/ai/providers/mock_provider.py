"""
Mock LLM Provider

For testing without calling real APIs.
"""
import logging
from typing import Dict, Any

from ..interfaces import LLMResponse
from .base_provider import BaseLLMProvider


logger = logging.getLogger(__name__)


class MockLLMProvider(BaseLLMProvider):
    """
    Mock provider for testing.
    
    Returns predefined test steps without calling any LLM API.
    Useful for:
    - Unit testing
    - Development without API keys
    - CI/CD pipelines
    """
    
    def __init__(self):
        """Initialize mock provider."""
        super().__init__()
        logger.info("Mock provider initialized (no API calls)")
    
    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Generate mock test steps.
        
        Returns a simple navigation and click flow.
        """
        logger.info(f"Mock: Generating test steps for {target_url}")
        
        mock_steps = [
            {
                "action": "goto",
                "url": target_url,
                "description": f"Navigate to {target_url}"
            },
            {
                "action": "wait_time",
                "timeout": 2000,
                "description": "Wait for page to load"
            },
            {
                "action": "click",
                "selector": "button",
                "description": "Click the first button"
            }
        ]
        
        return LLMResponse(
            steps=mock_steps,
            raw_response="Mock response - no actual LLM call made",
            provider="Mock",
            model="mock-v1",
            tokens_used=0
        )
    
    async def generate_completion(self, prompt: str) -> str:
        """Generate mock completion."""
        logger.info("Mock: Generating completion")
        return f"Mock completion for prompt: {prompt[:50]}..."
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "Mock"

