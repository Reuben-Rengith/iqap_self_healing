"""
AI Infrastructure

LLM providers, prompts, and orchestration for test generation.

Usage:
    from infrastructure.ai import LLMProviderFactory
    
    provider = LLMProviderFactory.create("groq", api_key="...")
    response = await provider.generate_test_steps(
        prompt="Click login button",
        target_url="https://example.com"
    )
"""

from .factory import LLMProviderFactory
from .interfaces import ILLMProvider, LLMResponse
from .providers import (
    GroqProvider,
    MockLLMProvider,
    OpenAIProvider,
    ClaudeProvider,
    GeminiProvider
)

__all__ = [
    "LLMProviderFactory",
    "ILLMProvider",
    "LLMResponse",
    "GroqProvider",
    "MockLLMProvider",
    "OpenAIProvider",
    "ClaudeProvider",
    "GeminiProvider",
]

