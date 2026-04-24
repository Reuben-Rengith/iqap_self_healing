"""
Claude Provider

Anthropic Claude API implementation for LLM test generation.
Uses Claude models (Sonnet, Opus, Haiku).
"""
import os
import logging
from typing import Dict, Any
from anthropic import AsyncAnthropic

from ..interfaces import LLMResponse
from .base_provider import BaseLLMProvider


logger = logging.getLogger(__name__)


class ClaudeProvider(BaseLLMProvider):
    """
    Anthropic Claude API provider.
    
    Features:
    - Claude 3 model support (Opus, Sonnet, Haiku)
    - Proxy configuration support
    - Strong reasoning capabilities
    
    Environment variables:
    - CLAUDE_API_KEY: Anthropic API key (required)
    - CLAUDE_MODEL: Model to use (default: claude-3-5-sonnet-20241022)
    - HTTP_PROXY, HTTPS_PROXY: Proxy settings
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "claude-3-5-sonnet-20241022",
        http_proxy: str = None,
        https_proxy: str = None,
        timeout: int = 60
    ):
        """
        Initialize Claude provider.
        
        Args:
            api_key: Anthropic API key
            model: Model name (default: claude-3-5-sonnet-20241022)
            http_proxy: HTTP proxy URL
            https_proxy: HTTPS proxy URL
            timeout: Request timeout in seconds
        """
        super().__init__()
        
        if not api_key:
            raise ValueError("CLAUDE_API_KEY is required")
        
        self.model = model
        
        # Configure proxy if provided
        http_client_kwargs = {}
        if http_proxy or https_proxy:
            proxies = {}
            if http_proxy:
                proxies['http://'] = http_proxy
                logger.info(f"Set HTTP proxy for Claude")
            if https_proxy:
                proxies['https://'] = https_proxy
                logger.info(f"Set HTTPS proxy for Claude")
            http_client_kwargs['proxies'] = proxies
        
        # Initialize Anthropic client
        self.client = AsyncAnthropic(
            api_key=api_key,
            timeout=timeout,
            **http_client_kwargs
        )
        
        logger.info(f"Claude provider initialized (model={self.model})")
    
    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Generate test steps using Claude API.
        
        Args:
            prompt: Natural language test description
            target_url: URL being tested
            page_elements: DOM elements from page
            
        Returns:
            LLMResponse with generated steps
        """
        try:
            logger.info(f"Claude: Generating test steps for {target_url}")
            
            # Create system prompt (with mode detection based on user's prompt)
            system_prompt = self._create_system_prompt(page_elements, prompt)
            
            # Create user prompt
            user_prompt = f"Target URL: {target_url}\n\nTest Instructions: {prompt}"
            
            # Call Claude API
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                temperature=0.1,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            # Extract response
            raw_content = response.content[0].text.strip()
            tokens_used = response.usage.input_tokens + response.usage.output_tokens if hasattr(response, 'usage') else 0
            
            # Parse response
            return self._parse_llm_response(
                raw_response=raw_content,
                provider_name="Claude",
                model_name=self.model,
                tokens_used=tokens_used,
                user_prompt=prompt,  # Pass prompt for prescriptive mode detection
                page_elements=page_elements  # Pass for selector validation
            )
            
        except Exception as e:
            logger.error(f"Claude generation failed: {e}")
            return LLMResponse(
                steps=[],
                raw_response=str(e),
                provider="Claude",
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
            logger.info("Claude: Generating completion")
            
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=2048,  # Increased from 1024 to prevent JSON truncation in self-healing
                temperature=0.7,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            
            return response.content[0].text.strip()
            
        except Exception as e:
            logger.error(f"Claude completion failed: {e}")
            return f"Error: {str(e)}"
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "Claude"
