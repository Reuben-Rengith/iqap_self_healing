"""
Gemini Provider

Google Gemini API implementation for LLM test generation.
Uses Gemini models (Pro, Flash).

When SSL verification fails (corporate proxy), falls back to direct REST API calls.
"""
import os
import ssl
import json
import asyncio
import logging
from typing import Dict, Any
import requests
import google.generativeai as genai

from ..interfaces import LLMResponse
from .base_provider import BaseLLMProvider


logger = logging.getLogger(__name__)


def _disable_ssl_verification():
    """
    Disable SSL verification for gRPC/httpx/urllib3 used by Gemini SDK.
    This is needed when behind corporate proxies with SSL inspection.
    """
    import urllib3
    import warnings
    
    # Disable urllib3 SSL warnings
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    # Set environment variables to disable SSL verification for gRPC
    os.environ['GRPC_SSL_CIPHER_SUITES'] = 'HIGH+ECDSA'
    os.environ['GRPC_DEFAULT_SSL_ROOTS_FILE_PATH'] = ''
    
    # Set environment variable to disable SSL verification for requests/urllib3
    os.environ['CURL_CA_BUNDLE'] = ''
    os.environ['REQUESTS_CA_BUNDLE'] = ''
    os.environ['SSL_CERT_FILE'] = ''
    
    # Disable SSL verification globally for this process
    # This affects the underlying httpx/aiohttp clients
    ssl._create_default_https_context = ssl._create_unverified_context
    
    
    # Suppress SSL warnings
    warnings.filterwarnings('ignore', message='Unverified HTTPS request')
    
    logger.warning("SSL verification disabled for Gemini provider!")


def _create_unverified_ssl_context():
    """Create an SSL context that doesn't verify certificates."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class GeminiProvider(BaseLLMProvider):
    """
    Google Gemini API provider.
    
    Features:
    - Gemini Pro and Flash model support
    - Fast and efficient inference
    - Large context windows
    
    Environment variables:
    - GEMINI_API_KEY: Google AI API key (required)
    - GEMINI_MODEL: Model to use (default: gemini-2.5-flash-lite)
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash-lite",
        timeout: int = 60,
        http_proxy: str = None,
        https_proxy: str = None,
        ssl_verify: bool = True,
        **kwargs  # Accept any additional kwargs for compatibility
    ):
        """
        Initialize Gemini provider.
        
        Args:
            api_key: Google AI API key
            model: Model name (default: gemini-2.5-flash-lite)
            timeout: Request timeout in seconds
            http_proxy: HTTP proxy URL
            https_proxy: HTTPS proxy URL
            ssl_verify: Whether to verify SSL certificates (default: True)
            **kwargs: Additional arguments (ignored for compatibility)
        """
        super().__init__()
        
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required")
        
        self.model = model
        
        # Debug: Log the ssl_verify value received
        logger.info(f"Gemini provider init: ssl_verify={ssl_verify} (type={type(ssl_verify).__name__})")
        
        # Check if SSL should be disabled (from parameter or environment)
        # ssl_verify=False means disable_ssl=True
        disable_ssl = not ssl_verify
        
        # Also check environment variable
        env_disable = os.environ.get('DISABLE_SSL_VERIFY', 'false').lower() == 'true'
        env_ssl_verify = os.environ.get('SSL_VERIFY', 'true').lower()
        if env_disable or env_ssl_verify == 'false':
            disable_ssl = True
            logger.info(f"SSL disabled via environment: DISABLE_SSL_VERIFY={env_disable}, SSL_VERIFY={env_ssl_verify}")
        
        logger.info(f"Final disable_ssl decision: {disable_ssl}")
        
        # Disable SSL verification if requested (needed for corporate proxies)
        if disable_ssl:
            _disable_ssl_verification()
        
        # Set proxy environment variables if provided
        proxy = https_proxy or http_proxy
        if proxy:
            logger.info(f"Setting proxy environment variables for Gemini: {proxy}")
            os.environ['HTTP_PROXY'] = proxy
            os.environ['HTTPS_PROXY'] = proxy
        
        # Store API key and SSL settings for direct API calls
        self.api_key = api_key
        self.disable_ssl = disable_ssl
        
        # Try to use the genai SDK first, but fall back to direct API calls if needed
        if not disable_ssl:
            try:
                genai.configure(api_key=api_key, transport='rest')
                self.client = genai.GenerativeModel(model)
                self.use_direct_api = False
                logger.info("Gemini configured with SDK (REST transport)")
            except Exception as e:
                logger.warning(f"Failed to initialize Gemini SDK: {e}")
                self.use_direct_api = True
        else:
            # When SSL is disabled, always use direct API calls with requests
            # The genai SDK doesn't support disabling SSL verification
            self.use_direct_api = True
            self.client = None
            logger.info("Gemini will use direct REST API calls (SSL verification disabled)")
        
        logger.info(f"Gemini provider initialized (model={self.model}, direct_api={self.use_direct_api})")
    
    def _call_gemini_api_direct(self, prompt: str, temperature: float = 0.1, max_tokens: int = 2048) -> str:
        """
        Make direct REST API call to Gemini with SSL verification disabled.
        
        Args:
            prompt: The prompt to send
            temperature: Temperature for generation
            max_tokens: Maximum tokens to generate
            
        Returns:
            Generated text response
        """
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        
        headers = {
            "Content-Type": "application/json",
        }
        
        params = {
            "key": self.api_key
        }
        
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            }
        }
        
        # Make request with SSL verification disabled
        response = requests.post(
            url,
            headers=headers,
            params=params,
            json=payload,
            verify=not self.disable_ssl,  # Disable SSL verification if needed
            timeout=120
        )
        
        if response.status_code != 200:
            error_msg = f"Gemini API error: {response.status_code} - {response.text}"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        result = response.json()
        
        # Extract text from response
        try:
            text = result["candidates"][0]["content"]["parts"][0]["text"]
            return text.strip()
        except (KeyError, IndexError) as e:
            logger.error(f"Failed to parse Gemini response: {result}")
            raise Exception(f"Failed to parse Gemini response: {e}")

    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Generate test steps using Gemini API.
        
        Args:
            prompt: Natural language test description
            target_url: URL being tested
            page_elements: DOM elements from page
            
        Returns:
            LLMResponse with generated steps
        """
        try:
            logger.info(f"Gemini: Generating test steps for {target_url}")
            
            # Create system prompt (with mode detection based on user's prompt)
            system_prompt = self._create_system_prompt(page_elements, prompt)
            
            # Create combined prompt (Gemini doesn't have separate system messages)
            combined_prompt = f"{system_prompt}\n\nTarget URL: {target_url}\n\nTest Instructions: {prompt}"
            
            tokens_used = 0
            
            if self.use_direct_api:
                # Use direct REST API call with SSL verification control
                logger.info("Using direct REST API call (SSL verification disabled)")
                raw_content = self._call_gemini_api_direct(
                    combined_prompt,
                    temperature=0.1,
                    max_tokens=2048
                )
            else:
                # Use the SDK
                response = await asyncio.to_thread(
                    self.client.generate_content,
                    combined_prompt,
                    generation_config=genai.GenerationConfig(
                        temperature=0.1,
                        max_output_tokens=2048,
                    )
                )
                raw_content = response.text.strip()
                if hasattr(response, 'usage_metadata'):
                    tokens_used = response.usage_metadata.total_token_count
            
            # Parse response
            return self._parse_llm_response(
                raw_response=raw_content,
                provider_name="Gemini",
                model_name=self.model,
                tokens_used=tokens_used,
                user_prompt=prompt,  # Pass prompt for prescriptive mode detection
                page_elements=page_elements  # Pass for selector validation
            )
            
        except Exception as e:
            logger.error(f"Gemini generation failed: {e}")
            return LLMResponse(
                steps=[],
                raw_response=str(e),
                provider="Gemini",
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
            logger.info("Gemini: Generating completion")
            
            if self.use_direct_api:
                # Use direct REST API call with SSL verification control
                return self._call_gemini_api_direct(
                    prompt,
                    temperature=0.7,
                    max_tokens=2048  # Increased from 1024 to prevent JSON truncation in self-healing
                )
            else:
                # Use the SDK
                response = await asyncio.to_thread(
                    self.client.generate_content,
                    prompt,
                    generation_config=genai.GenerationConfig(
                        temperature=0.7,
                        max_output_tokens=2048,  # Increased from 1024 to prevent JSON truncation in self-healing
                    )
                )
                return response.text.strip()
            
        except Exception as e:
            logger.error(f"Gemini completion failed: {e}")
            return f"Error: {str(e)}"
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "Gemini"
