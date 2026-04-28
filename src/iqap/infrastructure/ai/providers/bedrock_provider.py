"""
AWS Bedrock Provider

AWS Bedrock API implementation for LLM test generation.
Uses AWS Bedrock's Converse API to support multiple foundation models.

Features:
- Supports multiple models (Claude, Llama, Mistral, Titan, etc.)
- AWS IAM authentication (access key/secret key or IAM role)
- Region configuration
- Retry logic for transient errors
"""
import os
import json
import logging
from typing import Dict, Any, Optional

from ..interfaces import LLMResponse
from .base_provider import BaseLLMProvider


logger = logging.getLogger(__name__)


# Default models for AWS Bedrock
BEDROCK_DEFAULT_MODEL = "anthropic.claude-3-5-sonnet-20241022-v2:0"

# Supported model families and their default model IDs
BEDROCK_MODEL_FAMILIES = {
    "claude": "anthropic.claude-3-5-sonnet-20241022-v2:0",
    "claude-instant": "anthropic.claude-instant-v1",
    "claude-3-haiku": "anthropic.claude-3-haiku-20240307-v1:0",
    "claude-3-sonnet": "anthropic.claude-3-sonnet-20240229-v1:0",
    "claude-3-opus": "anthropic.claude-3-opus-20240229-v1:0",
    "claude-3.5-sonnet": "anthropic.claude-3-5-sonnet-20241022-v2:0",
    "llama": "meta.llama3-70b-instruct-v1:0",
    "llama3": "meta.llama3-70b-instruct-v1:0",
    "llama3-8b": "meta.llama3-8b-instruct-v1:0",
    "llama3-70b": "meta.llama3-70b-instruct-v1:0",
    "mistral": "mistral.mistral-large-2402-v1:0",
    "mistral-large": "mistral.mistral-large-2402-v1:0",
    "mistral-small": "mistral.mistral-small-2402-v1:0",
    "titan": "amazon.titan-text-premier-v1:0",
    "titan-express": "amazon.titan-text-express-v1",
    "titan-lite": "amazon.titan-text-lite-v1",
}


class BedrockProvider(BaseLLMProvider):
    """
    AWS Bedrock API provider.
    
    Features:
    - Multiple model support (Claude, Llama, Mistral, Titan)
    - AWS credential configuration (access key/secret key or IAM role)
    - Region-aware
    - Retry logic for transient errors
    
    Environment variables:
    - AWS_ACCESS_KEY_ID: AWS access key (optional if using IAM role)
    - AWS_SECRET_ACCESS_KEY: AWS secret key (optional if using IAM role)
    - AWS_REGION or AWS_DEFAULT_REGION: AWS region (required)
    - BEDROCK_MODEL: Model ID to use (default: anthropic.claude-3-5-sonnet-20241022-v2:0)
    """
    
    def __init__(
        self,
        aws_access_key_id: str = None,
        aws_secret_access_key: str = None,
        aws_region: str = None,
        model: str = None,
        timeout: int = 60,
        temperature: float = 0.1,
        max_tokens: int = 2048,
        **kwargs
    ):
        """
        Initialize AWS Bedrock provider.
        
        Args:
            aws_access_key_id: AWS access key ID (optional if using IAM role)
            aws_secret_access_key: AWS secret access key (optional if using IAM role)
            aws_region: AWS region for Bedrock service
            model: Model ID or family name (e.g., "claude", "llama3", or full ID)
            timeout: Request timeout in seconds
            temperature: Sampling temperature for Converse inferenceConfig
            max_tokens: maxTokens for Converse inferenceConfig
        """
        super().__init__()
        self.temperature = float(temperature)
        self.max_tokens = int(max_tokens)
        
        # Lazy import boto3 to avoid issues if not installed
        try:
            import boto3
            from botocore.config import Config
        except ImportError:
            raise ImportError(
                "boto3 is required for AWS Bedrock provider. "
                "Install it with: pip install boto3"
            )
        
        # Determine region
        self.region = aws_region or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
        if not self.region:
            raise ValueError(
                "AWS region is required for Bedrock. "
                "Set AWS_REGION environment variable or pass aws_region parameter."
            )
        
        # Resolve model ID from family name if needed
        self.model = self._resolve_model_id(model or BEDROCK_DEFAULT_MODEL)
        self.timeout = timeout
        
        # Configure boto3 client
        client_config = Config(
            read_timeout=timeout,
            connect_timeout=30,
            retries={
                'max_attempts': 3,
                'mode': 'adaptive'
            }
        )
        
        # Build session kwargs
        session_kwargs = {}
        if aws_access_key_id and aws_secret_access_key:
            session_kwargs['aws_access_key_id'] = aws_access_key_id
            session_kwargs['aws_secret_access_key'] = aws_secret_access_key
            logger.info("Using provided AWS credentials for Bedrock")
        else:
            logger.info("Using default AWS credential chain for Bedrock")
        
        # Create boto3 session and client
        session = boto3.Session(
            region_name=self.region,
            **session_kwargs
        )
        
        self.client = session.client(
            'bedrock-runtime',
            config=client_config
        )
        
        logger.info(f"AWS Bedrock provider initialized (region={self.region}, model={self.model})")
    
    def _resolve_model_id(self, model: str) -> str:
        """
        Resolve model family name to full model ID.
        
        Args:
            model: Model family name or full model ID
            
        Returns:
            Full model ID for Bedrock
        """
        # Check if it's a family name
        model_lower = model.lower()
        if model_lower in BEDROCK_MODEL_FAMILIES:
            resolved = BEDROCK_MODEL_FAMILIES[model_lower]
            logger.info(f"Resolved model '{model}' to '{resolved}'")
            return resolved
        
        # Assume it's already a full model ID
        return model
    
    def _call_bedrock_converse(
        self,
        messages: list,
        system_prompt: str = None,
        temperature: float = 0.1,
        max_tokens: int = 2048
    ) -> tuple:
        """
        Call Bedrock using the Converse API.
        
        The Converse API provides a unified interface for all models in Bedrock.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            system_prompt: Optional system prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens in response
            
        Returns:
            Tuple of (response_text, tokens_used)
        """
        try:
            # Build the request
            request_params = {
                'modelId': self.model,
                'messages': [
                    {
                        'role': msg['role'],
                        'content': [{'text': msg['content']}]
                    }
                    for msg in messages
                ],
                'inferenceConfig': {
                    'maxTokens': max_tokens,
                    'temperature': temperature,
                }
            }
            
            # Add system prompt if provided
            if system_prompt:
                request_params['system'] = [{'text': system_prompt}]
            
            logger.debug(f"Calling Bedrock Converse API with model: {self.model}")
            
            # Make the API call
            response = self.client.converse(**request_params)
            
            # Extract response content
            output = response.get('output', {})
            message = output.get('message', {})
            content_blocks = message.get('content', [])
            
            # Combine all text blocks
            response_text = ''
            for block in content_blocks:
                if 'text' in block:
                    response_text += block['text']
            
            # Extract token usage
            usage = response.get('usage', {})
            tokens_used = usage.get('inputTokens', 0) + usage.get('outputTokens', 0)
            
            logger.debug(f"Bedrock response received ({tokens_used} tokens)")
            
            return response_text.strip(), tokens_used
            
        except Exception as e:
            logger.error(f"Bedrock Converse API error: {e}")
            raise
    
    async def generate_test_steps(
        self,
        prompt: str,
        target_url: str,
        page_elements: Dict[str, Any] = None
    ) -> LLMResponse:
        """
        Generate test steps using AWS Bedrock.
        
        Args:
            prompt: Natural language test description
            target_url: URL being tested
            page_elements: DOM elements from page
            
        Returns:
            LLMResponse with generated steps
        """
        try:
            logger.info(f"Bedrock: Generating test steps for {target_url}")
            
            # Create system prompt (with mode detection based on user's prompt)
            system_prompt = self._create_system_prompt(page_elements, prompt)
            
            # Create user prompt
            user_prompt = f"Target URL: {target_url}\n\nTest Instructions: {prompt}"
            
            # Call Bedrock API
            raw_content, tokens_used = self._call_bedrock_converse(
                messages=[
                    {"role": "user", "content": user_prompt}
                ],
                system_prompt=system_prompt,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            
            # Parse response
            return self._parse_llm_response(
                raw_response=raw_content,
                provider_name="Bedrock",
                model_name=self.model,
                tokens_used=tokens_used,
                user_prompt=prompt,
                page_elements=page_elements
            )
            
        except Exception as e:
            logger.error(f"Bedrock generation failed: {e}")
            return LLMResponse(
                steps=[],
                raw_response=str(e),
                provider="Bedrock",
                model=self.model,
                tokens_used=0
            )
    
    async def generate_completion(self, prompt: str) -> str:
        """
        Generate text completion using AWS Bedrock.
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated text
        """
        try:
            logger.info("Bedrock: Generating completion")
            
            response_text, _ = self._call_bedrock_converse(
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            
            return response_text
            
        except Exception as e:
            logger.error(f"Bedrock completion failed: {e}")
            return f"Error: {str(e)}"
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "Bedrock"
    
    @staticmethod
    def get_available_models() -> Dict[str, str]:
        """
        Get dictionary of available model families and their IDs.
        
        Returns:
            Dict mapping family names to model IDs
        """
        return BEDROCK_MODEL_FAMILIES.copy()
