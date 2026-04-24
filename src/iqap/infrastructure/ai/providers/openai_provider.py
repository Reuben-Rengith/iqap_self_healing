"""
OpenAI Provider

OpenAI API implementation for LLM test generation.
Uses OpenAI's GPT models.
"""
import os
import logging
from typing import Dict, Any, Optional, TYPE_CHECKING

# Lazy import to avoid requiring openai package unless actually used
if TYPE_CHECKING:
    from openai import AsyncOpenAI

from ..interfaces import LLMResponse
from .base_provider import BaseLLMProvider


logger = logging.getLogger(__name__)


class OpenAIProvider(BaseLLMProvider):
    """
    OpenAI API provider.
    
    Features:
    - GPT-3.5 and GPT-4 model support
    - Proxy and SSL configuration support
    - Corporate network friendly
    
    Environment variables:
    - OPENAI_API_KEY: OpenAI API key (required)
    - OPENAI_MODEL: Model to use (default: gpt-4o-mini)
    - HTTP_PROXY, HTTPS_PROXY, NO_PROXY: Proxy settings
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        http_proxy: str = None,
        https_proxy: str = None,
        timeout: int = 60
    ):
        """
        Initialize OpenAI provider.
        
        Args:
            api_key: OpenAI API key
            model: Model name (default: gpt-4o-mini)
            http_proxy: HTTP proxy URL
            https_proxy: HTTPS proxy URL
            timeout: Request timeout in seconds
        """
        super().__init__()
        
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required")
        
        self.model = model
        
        # Configure proxy if provided
        http_client_kwargs = {}
        if http_proxy or https_proxy:
            proxies = {}
            if http_proxy:
                proxies['http://'] = http_proxy
                logger.info(f"Set HTTP proxy for OpenAI")
            if https_proxy:
                proxies['https://'] = https_proxy
                logger.info(f"Set HTTPS proxy for OpenAI")
            http_client_kwargs['proxies'] = proxies
        
        # Initialize OpenAI client (lazy import to avoid dependency if not used)
        try:
            from openai import AsyncOpenAI
        except ImportError:
            raise ImportError(
                "The 'openai' package is required to use OpenAIProvider. "
                "Install it with: pip install openai"
            )
        
        self.client = AsyncOpenAI(
            api_key=api_key,
            timeout=timeout,
            **http_client_kwargs
        )
        
        logger.info(f"OpenAI provider initialized (model={self.model})")
    
    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Generate test steps using OpenAI API.
        
        Args:
            prompt: Natural language test description
            target_url: URL being tested
            page_elements: DOM elements from page
            
        Returns:
            LLMResponse with generated steps
        """
        try:
            logger.info(f"OpenAI: Generating test steps for {target_url}")
            
            # Create system prompt (with mode detection based on user's prompt)
            system_prompt = self._create_system_prompt(page_elements, prompt)
            
            # Create user prompt
            user_prompt = f"Target URL: {target_url}\n\nTest Instructions: {prompt}"
            
            # Call OpenAI API
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                max_tokens=2048
            )
            
            # Extract response
            raw_content = response.choices[0].message.content.strip()
            tokens_used = response.usage.total_tokens if response.usage else 0
            
            # Parse response
            return self._parse_llm_response(
                raw_response=raw_content,
                provider_name="OpenAI",
                model_name=self.model,
                tokens_used=tokens_used,
                user_prompt=prompt,  # Pass prompt for prescriptive mode detection
                page_elements=page_elements  # Pass for selector validation
            )
            
        except Exception as e:
            logger.error(f"OpenAI generation failed: {e}")
            return LLMResponse(
                steps=[],
                raw_response=str(e),
                provider="OpenAI",
                model=self.model,
                tokens_used=0
            )
    
    async def generate_completion(self, prompt: str) -> str:
        """
        Generate text completion.
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated text
        """
        try:
            logger.info("OpenAI: Generating completion")
            
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=2048  # Increased from 1024 to prevent JSON truncation in self-healing
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"OpenAI completion failed: {e}")
            return f"Error: {str(e)}"
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "OpenAI"
