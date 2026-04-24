"""
Groq Provider

Groq API implementation for LLM test generation.
Uses Groq's fast inference API (llama2, mixtral models).

Features:
- Automatic retry with exponential backoff for connection errors
- Rate limit awareness with proactive waiting
- Proxy and SSL configuration support
"""
import os
import re
import logging
import httpx
import time
import random
from typing import Dict, Any, Tuple
from groq import Groq

from ..interfaces import LLMResponse
from .base_provider import BaseLLMProvider


logger = logging.getLogger(__name__)


# Rate limit configuration
RATE_LIMIT_TOKEN_THRESHOLD = 2000  # Start waiting when tokens drop below this
RATE_LIMIT_REQUEST_THRESHOLD = 50  # Start waiting when requests drop below this
MAX_RETRY_ATTEMPTS = 5  # Maximum retry attempts for connection errors
MIN_RETRY_WAIT = 2  # Minimum wait time between retries (seconds)
MAX_RETRY_WAIT = 60  # Maximum wait time between retries (seconds)


class GroqProvider(BaseLLMProvider):
    """
    Groq API provider with enhanced resilience.
    
    Features:
    - Fast inference with Llama2/Mixtral models
    - Automatic retry with exponential backoff for connection errors
    - Rate limit awareness with proactive waiting
    - Proxy and SSL configuration support
    - Corporate network friendly
    
    Environment variables:
    - GROQ_API_KEY: Groq API key (required)
    - GROQ_MODEL: Model to use (default: llama-3.3-70b-versatile)
    - HTTP_PROXY, HTTPS_PROXY, NO_PROXY: Proxy settings
    - SSL_VERIFY: SSL verification (true/false)
    """
    
    def __init__(
        self,
        api_key: str,
        model: str = "llama-3.3-70b-versatile",  # Changed to better instruction-following model
        http_proxy: str = None,
        https_proxy: str = None,
        no_proxy: str = None,
        ssl_verify: bool = True,
        ssl_cert_file: str = None,
        timeout: int = 60
    ):
        """
        Initialize Groq provider.
        
        Args:
            api_key: Groq API key
            model: Model name (default: llama-3.3-70b-versatile)
            http_proxy: HTTP proxy URL
            https_proxy: HTTPS proxy URL
            no_proxy: No proxy exceptions
            ssl_verify: Enable SSL verification
            ssl_cert_file: Path to SSL certificate file
            timeout: Request timeout in seconds
        """
        super().__init__()
        
        if not api_key:
            raise ValueError("GROQ_API_KEY is required")
        
        self.model = model
        self.timeout = timeout
        
        # Rate limit state tracking
        self._remaining_tokens: int = 12000  # Default Groq limit
        self._remaining_requests: int = 1000  # Default Groq limit
        self._token_reset_time: float = 0  # Unix timestamp when tokens reset
        self._request_reset_time: float = 0  # Unix timestamp when requests reset
        self._last_request_time: float = 0  # Track request timing
        
        # Configure proxy settings
        if http_proxy:
            os.environ['HTTP_PROXY'] = http_proxy
            logger.info(f"Set HTTP_PROXY: {http_proxy}")
        if https_proxy:
            os.environ['HTTPS_PROXY'] = https_proxy
            logger.info(f"Set HTTPS_PROXY: {https_proxy}")
        if no_proxy:
            os.environ['NO_PROXY'] = no_proxy
            logger.info(f"Set NO_PROXY: {no_proxy}")
        
        # Configure SSL settings
        if ssl_cert_file:
            os.environ['REQUESTS_CA_BUNDLE'] = ssl_cert_file
            os.environ['SSL_CERT_FILE'] = ssl_cert_file
            logger.info(f"Set SSL_CERT_FILE: {ssl_cert_file}")
        
        # Initialize Groq client
        if not ssl_verify:
            logger.warning("SSL verification disabled!")
            os.environ['CURL_CA_BUNDLE'] = ""
            os.environ['REQUESTS_CA_BUNDLE'] = ""
            httpx_client = httpx.Client(verify=False, timeout=timeout)
            self.client = Groq(api_key=api_key, http_client=httpx_client)
        else:
            self.client = Groq(api_key=api_key)
        
        logger.info(f"Groq provider initialized (model={self.model})")
    
    def _parse_reset_time(self, reset_str: str) -> float:
        """
        Parse rate limit reset time string to seconds.
        
        Groq uses formats like: "1m26.4s", "52.125s", "33m7.2s"
        
        Args:
            reset_str: Reset time string from header
            
        Returns:
            Reset time in seconds
        """
        if not reset_str:
            return 60.0  # Default to 60 seconds
        
        try:
            total_seconds = 0.0
            
            # Match minutes (e.g., "33m" or "1m")
            minutes_match = re.search(r'(\d+)m', reset_str)
            if minutes_match:
                total_seconds += int(minutes_match.group(1)) * 60
            
            # Match seconds (e.g., "7.2s" or "52.125s")
            seconds_match = re.search(r'([\d.]+)s', reset_str)
            if seconds_match:
                total_seconds += float(seconds_match.group(1))
            
            return max(total_seconds, 1.0)  # At least 1 second
            
        except Exception as e:
            logger.warning(f"Failed to parse reset time '{reset_str}': {e}")
            return 60.0  # Default to 60 seconds
    
    def _update_rate_limits_from_response(self, response) -> None:
        """
        Update rate limit state from API response headers.
        
        The Groq SDK wraps httpx responses, so we extract from the raw response
        when available, or use response metadata.
        """
        try:
            # The Groq response object has x_groq metadata
            if hasattr(response, '_raw_response') and response._raw_response:
                headers = response._raw_response.headers
            else:
                # Try to get from response headers directly (varies by SDK version)
                headers = getattr(response, 'headers', {})
            
            if headers:
                # Extract rate limit info
                remaining_tokens = headers.get('x-ratelimit-remaining-tokens')
                remaining_requests = headers.get('x-ratelimit-remaining-requests')
                token_reset = headers.get('x-ratelimit-reset-tokens')
                request_reset = headers.get('x-ratelimit-reset-requests')
                
                if remaining_tokens:
                    self._remaining_tokens = int(remaining_tokens)
                if remaining_requests:
                    self._remaining_requests = int(remaining_requests)
                if token_reset:
                    self._token_reset_time = time.time() + self._parse_reset_time(token_reset)
                if request_reset:
                    self._request_reset_time = time.time() + self._parse_reset_time(request_reset)
                
                logger.debug(
                    f"Rate limits: {self._remaining_tokens} tokens, "
                    f"{self._remaining_requests} requests remaining"
                )
                
        except Exception as e:
            logger.debug(f"Could not extract rate limit headers: {e}")
    
    def _check_and_wait_for_rate_limits(self) -> None:
        """
        Check current rate limit state and wait if necessary.
        
        Proactively waits before hitting rate limits to avoid 429 errors.
        """
        current_time = time.time()
        
        # Check if we're low on tokens
        if self._remaining_tokens < RATE_LIMIT_TOKEN_THRESHOLD:
            wait_time = max(0, self._token_reset_time - current_time)
            if wait_time > 0:
                # Cap wait time to avoid excessive delays
                wait_time = min(wait_time, MAX_RETRY_WAIT)
                logger.warning(
                    f"Rate limit: Low tokens ({self._remaining_tokens}), "
                    f"waiting {wait_time:.1f}s for reset..."
                )
                time.sleep(wait_time)
                # Reset tracking after wait
                self._remaining_tokens = 12000
        
        # Check if we're low on requests
        if self._remaining_requests < RATE_LIMIT_REQUEST_THRESHOLD:
            wait_time = max(0, self._request_reset_time - current_time)
            if wait_time > 0:
                wait_time = min(wait_time, MAX_RETRY_WAIT)
                logger.warning(
                    f"Rate limit: Low requests ({self._remaining_requests}), "
                    f"waiting {wait_time:.1f}s for reset..."
                )
                time.sleep(wait_time)
                # Reset tracking after wait
                self._remaining_requests = 1000
        
        # Minimum delay between requests to avoid bursting
        time_since_last = current_time - self._last_request_time
        if time_since_last < 0.1:  # 100ms minimum between requests
            time.sleep(0.1 - time_since_last)
        
        self._last_request_time = time.time()
    
    def _is_retryable_error(self, exception: Exception) -> bool:
        """
        Check if an exception is retryable.
        
        Args:
            exception: The exception to check
            
        Returns:
            True if the error is retryable
        """
        # Connection errors (DNS, network issues)
        if isinstance(exception, httpx.ConnectError):
            return True
        
        # Timeout errors
        if isinstance(exception, (httpx.TimeoutException, httpx.ReadTimeout, httpx.ConnectTimeout)):
            return True
        
        # Check for rate limit errors (429)
        error_str = str(exception).lower()
        if '429' in error_str or 'rate limit' in error_str or 'too many requests' in error_str:
            return True
        
        # Check for connection-related errors in error message
        if any(term in error_str for term in ['connection', 'getaddrinfo', 'dns', 'network', 'timeout']):
            return True
        
        return False
    
    def _call_groq_api_with_retry(
        self,
        messages: list,
        temperature: float = 0.1,
        max_tokens: int = 2048
    ) -> Tuple[str, int]:
        """
        Call Groq API with retry logic and rate limit awareness.
        
        Args:
            messages: List of message dicts for the chat completion
            temperature: Sampling temperature
            max_tokens: Maximum tokens in response
            
        Returns:
            Tuple of (response_content, tokens_used)
            
        Raises:
            Exception: If all retries fail
        """
        last_exception = None
        
        for attempt in range(1, MAX_RETRY_ATTEMPTS + 1):
            try:
                # Check rate limits before making request
                self._check_and_wait_for_rate_limits()
                
                logger.debug(f"Groq API call attempt {attempt}/{MAX_RETRY_ATTEMPTS}")
                
                # Make the API call
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens
                )
                
                # Update rate limit tracking from response
                self._update_rate_limits_from_response(response)
                
                # Extract and return response
                content = response.choices[0].message.content.strip()
                tokens_used = response.usage.total_tokens if hasattr(response, 'usage') else 0
                
                if attempt > 1:
                    logger.info(f"Groq API call succeeded on attempt {attempt}")
                
                return content, tokens_used
                
            except Exception as e:
                last_exception = e
                
                if not self._is_retryable_error(e):
                    logger.error(f"Non-retryable Groq error: {e}")
                    raise
                
                if attempt < MAX_RETRY_ATTEMPTS:
                    # Calculate exponential backoff with jitter
                    wait_time = min(
                        MIN_RETRY_WAIT * (2 ** (attempt - 1)),
                        MAX_RETRY_WAIT
                    )
                    # Add small random jitter (±10%)
                    wait_time *= (0.9 + random.random() * 0.2)
                    
                    logger.warning(
                        f"Groq API error (attempt {attempt}/{MAX_RETRY_ATTEMPTS}): {e}"
                    )
                    logger.info(f"Retrying in {wait_time:.1f}s...")
                    time.sleep(wait_time)
                else:
                    logger.error(
                        f"Groq API failed after {MAX_RETRY_ATTEMPTS} attempts: {e}"
                    )
        
        # All retries exhausted
        raise last_exception or Exception("Groq API call failed after all retries")
    
    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Generate test steps using Groq API with retry and rate limit handling.
        
        Args:
            prompt: Natural language test description
            target_url: URL being tested
            page_elements: DOM elements from page
            
        Returns:
            LLMResponse with generated steps
        """
        try:
            logger.info(f"Groq: Generating test steps for {target_url}")
            
            # Create system prompt (with mode detection based on user's prompt)
            system_prompt = self._create_system_prompt(page_elements, prompt)
            
            # Create user prompt
            user_prompt = f"Target URL: {target_url}\n\nTest Instructions: {prompt}"
            
            # Call Groq API with retry logic
            raw_content, tokens_used = self._call_groq_api_with_retry(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                max_tokens=4096  # Increased for comprehensive test cases
            )
            
            # Parse response
            return self._parse_llm_response(
                raw_response=raw_content,
                provider_name="Groq",
                model_name=self.model,
                tokens_used=tokens_used,
                user_prompt=prompt,  # Pass prompt for prescriptive mode detection
                page_elements=page_elements  # Pass for selector validation
            )
            
        except Exception as e:
            logger.error(f"Groq generation failed: {e}")
            return LLMResponse(
                steps=[],
                raw_response=str(e),
                provider="Groq",
                model=self.model,
                tokens_used=0
            )
    
    async def generate_completion(self, prompt: str) -> str:
        """
        Generate text completion with retry and rate limit handling.
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated text
        """
        try:
            logger.info("Groq: Generating completion")
            
            # Call Groq API with retry logic
            content, _ = self._call_groq_api_with_retry(
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,  # Lowered from 0.7 for deterministic step-by-step generation
                max_tokens=2048  # Increased from 1024 to prevent JSON truncation in self-healing
            )
            
            return content
            
        except Exception as e:
            logger.error(f"Groq completion failed: {e}")
            return f"Error: {str(e)}"
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "Groq"

