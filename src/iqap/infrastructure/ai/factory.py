"""
LLM Provider Factory

Creates LLM provider instances based on configuration.
"""
import logging
import sys
from pathlib import Path
from typing import Optional

from .interfaces import ILLMProvider
from .providers import (
    GroqProvider,
    MockLLMProvider,
    OpenAIProvider,
    ClaudeProvider,
    GeminiProvider,
    BedrockProvider
)


logger = logging.getLogger(__name__)


class LLMProviderFactory:
    """
    Factory for creating LLM providers.
    
    Example:
        factory = LLMProviderFactory()
        provider = factory.create("groq", api_key="...")
        response = await provider.generate_test_steps(...)
    """
    
    @staticmethod
    def create(
        provider_name: str,
        api_key: str = None,
        model: str = None,
        **kwargs
    ) -> ILLMProvider:
        """
        Create LLM provider by name.
        
        Args:
            provider_name: Provider name ("groq", "openai", "claude", "gemini", "mock", "multi_agent")
            api_key: API key for the provider
            model: Model name to use
            **kwargs: Additional provider-specific options
            
        Returns:
            ILLMProvider instance
            
        Raises:
            ValueError: If provider name is unknown
        """
        provider_name = provider_name.lower()
        
        if provider_name == "groq":
            if not api_key:
                raise ValueError("api_key required for Groq provider")
            return GroqProvider(
                api_key=api_key,
                model=model or "mixtral-8x7b-32768",
                **kwargs
            )
        
        elif provider_name == "openai":
            if not api_key:
                raise ValueError("api_key required for OpenAI provider")
            kwargs.pop("ssl_cert_file", None)
            kwargs.pop("ssl_verify", None)
            return OpenAIProvider(
                api_key=api_key,
                model=model or "gpt-4o-mini",
                **kwargs
            )
        
        elif provider_name == "claude":
            if not api_key:
                raise ValueError("api_key required for Claude provider")
            return ClaudeProvider(
                api_key=api_key,
                model=model or "claude-3-5-sonnet-20241022",
                **kwargs
            )
        
        elif provider_name == "gemini":
            if not api_key:
                raise ValueError("api_key required for Gemini provider")
            return GeminiProvider(
                api_key=api_key,
                model=model or "gemini-2.5-flash-lite",
                **kwargs
            )
        
        elif provider_name == "bedrock":
            # AWS Bedrock uses AWS credentials, not a simple API key
            aws_access_key_id = kwargs.pop('aws_access_key_id', None)
            aws_secret_access_key = kwargs.pop('aws_secret_access_key', None)
            aws_region = kwargs.pop('aws_region', None)
            temperature = kwargs.pop('temperature', None)
            max_tokens = kwargs.pop('max_tokens', None)
            return BedrockProvider(
                aws_access_key_id=aws_access_key_id,
                aws_secret_access_key=aws_secret_access_key,
                aws_region=aws_region,
                model=model or "anthropic.claude-3-5-sonnet-20241022-v2:0",
                temperature=0.1 if temperature is None else float(temperature),
                max_tokens=2048 if max_tokens is None else int(max_tokens),
                **kwargs
            )
        
        elif provider_name == "mock":
            return MockLLMProvider()
        
        elif provider_name == "multi_agent":
            # Import MultiAgentOrchestrator (deferred import to avoid circular dependencies)
            try:
                # Add app path to sys.path if not already there
                app_path = Path(__file__).parent.parent.parent.parent / "app"
                if str(app_path) not in sys.path:
                    sys.path.insert(0, str(app_path))
                
                from app.agents.agent_provider import MultiAgentOrchestrator
                
                # For multi_agent, we create the orchestrator without a base LLM provider
                # The orchestrator will handle LLM selection per agent internally
                logger.info("Creating MultiAgentOrchestrator")
                return MultiAgentOrchestrator(llm_provider=None)
            except ImportError as e:
                logger.error(f"Failed to import MultiAgentOrchestrator: {e}")
                raise ValueError(
                    "multi_agent provider requires MultiAgentOrchestrator. "
                    "Falling back to groq provider."
                )
        
        else:
            raise ValueError(
                f"Unknown provider: {provider_name}. "
                f"Supported providers: groq, openai, claude, gemini, bedrock, mock, multi_agent"
            )
    
    @staticmethod
    def create_from_config(config: dict) -> ILLMProvider:
        """
        Create provider from configuration dict.
        
        Args:
            config: Dict with keys: provider, api_key, model, etc.
            
        Returns:
            ILLMProvider instance
        """
        provider_name = config.get("provider", "mock")
        api_key = config.get("api_key")
        model = config.get("model")
        
        # Extract additional kwargs
        kwargs = {
            k: v for k, v in config.items()
            if k not in ["provider", "api_key", "model"]
        }
        
        return LLMProviderFactory.create(
            provider_name=provider_name,
            api_key=api_key,
            model=model,
            **kwargs
        )
    
    @staticmethod
    def get_supported_providers() -> list[str]:
        """Get list of supported provider names."""
        return ["groq", "openai", "claude", "gemini", "bedrock", "mock", "multi_agent"]

