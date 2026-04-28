"""
Unit Tests for LLM Providers

Tests LLM provider implementations.
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch

from src.iqap.infrastructure.ai import LLMProviderFactory
from src.iqap.infrastructure.ai.providers import GroqProvider, MockLLMProvider
from src.iqap.infrastructure.ai.interfaces import LLMResponse


class TestLLMProviderFactory:
    """Test LLM Provider Factory."""
    
    def test_create_groq_provider(self):
        """Test creating Groq provider."""
        provider = LLMProviderFactory.create(
            "groq",
            api_key="test-key",
            model="mixtral-8x7b-32768"
        )
        
        assert isinstance(provider, GroqProvider)
        assert provider.model == "mixtral-8x7b-32768"
    
    def test_create_mock_provider(self):
        """Test creating mock provider."""
        provider = LLMProviderFactory.create("mock")
        
        assert isinstance(provider, MockLLMProvider)
    
    def test_create_unknown_provider(self):
        """Test creating unknown provider raises error."""
        with pytest.raises(ValueError, match="Unknown provider"):
            LLMProviderFactory.create("unknown")
    
    def test_create_groq_without_api_key(self):
        """Test creating Groq without API key raises error."""
        with pytest.raises(ValueError, match="api_key required"):
            LLMProviderFactory.create("groq")
    
    def test_create_from_config(self):
        """Test creating provider from config dict."""
        config = {
            "provider": "mock"
        }
        
        provider = LLMProviderFactory.create_from_config(config)
        
        assert isinstance(provider, MockLLMProvider)
    
    def test_get_supported_providers(self):
        """Test getting list of supported providers."""
        providers = LLMProviderFactory.get_supported_providers()
        
        assert "groq" in providers
        assert "mock" in providers


class TestMockLLMProvider:
    """Test Mock LLM Provider."""
    
    @pytest.mark.asyncio
    async def test_generate_test_steps(self):
        """Test generating test steps."""
        provider = MockLLMProvider()
        
        response = await provider.generate_test_steps(
            prompt="Click login button",
            target_url="https://example.com"
        )
        
        assert isinstance(response, LLMResponse)
        assert response.provider == "Mock"
        assert response.model == "mock-v1"
        assert len(response.steps) > 0
        assert response.steps[0]["action"] == "goto"
    
    @pytest.mark.asyncio
    async def test_generate_completion(self):
        """Test generating completion."""
        provider = MockLLMProvider()
        
        completion = await provider.generate_completion("Test prompt")
        
        assert isinstance(completion, str)
        assert "Mock completion" in completion
    
    def test_get_provider_name(self):
        """Test getting provider name."""
        provider = MockLLMProvider()
        
        assert provider.get_provider_name() == "Mock"


class TestGroqProvider:
    """Test Groq Provider."""
    
    def test_initialization_success(self):
        """Test successful initialization."""
        with patch('src.iqap.infrastructure.ai.providers.groq_provider.Groq'):
            provider = GroqProvider(
                api_key="test-key",
                model="mixtral-8x7b-32768"
            )
            
            assert provider.model == "mixtral-8x7b-32768"
    
    def test_initialization_without_api_key(self):
        """Test initialization without API key raises error."""
        with pytest.raises(ValueError, match="GROQ_API_KEY"):
            GroqProvider(api_key=None)
    
    @pytest.mark.asyncio
    async def test_generate_test_steps_success(self):
        """Test generating test steps successfully."""
        with patch('src.iqap.infrastructure.ai.providers.groq_provider.Groq') as MockGroq:
            # Mock Groq client response
            mock_client = Mock()
            mock_response = Mock()
            mock_response.choices = [Mock()]
            mock_response.choices[0].message.content = '''
            {
                "steps": [
                    {
                        "action": "goto",
                        "url": "https://example.com",
                        "description": "Navigate to website"
                    },
                    {
                        "action": "click",
                        "selector": "#login",
                        "description": "Click login button"
                    }
                ]
            }
            '''
            mock_response.usage.total_tokens = 100
            # Use regular Mock, not AsyncMock - the Groq client method is synchronous
            mock_client.chat.completions.create = Mock(return_value=mock_response)
            MockGroq.return_value = mock_client
            
            provider = GroqProvider(
                api_key="test-key",
                model="mixtral-8x7b-32768"
            )
            
            response = await provider.generate_test_steps(
                prompt="Click login",
                target_url="https://example.com"
            )
            
            assert isinstance(response, LLMResponse)
            assert response.provider == "Groq"
            assert response.model == "mixtral-8x7b-32768"
            assert len(response.steps) == 2
            assert response.steps[0]["action"] == "goto"
            assert response.steps[1]["action"] == "click"
            assert response.tokens_used == 100
    
    @pytest.mark.asyncio
    async def test_generate_test_steps_failure(self):
        """Test handling generation failure."""
        with patch('src.iqap.infrastructure.ai.providers.groq_provider.Groq') as MockGroq:
            mock_client = Mock()
            # Use regular Mock, not AsyncMock - the Groq client method is synchronous
            mock_client.chat.completions.create = Mock(
                side_effect=Exception("API Error")
            )
            MockGroq.return_value = mock_client
            
            provider = GroqProvider(
                api_key="test-key",
                model="mixtral-8x7b-32768"
            )
            
            response = await provider.generate_test_steps(
                prompt="test",
                target_url="https://example.com"
            )
            
            # Should return empty response on error
            assert isinstance(response, LLMResponse)
            assert len(response.steps) == 0
            assert "API Error" in response.raw_response
    
    @pytest.mark.asyncio
    async def test_generate_completion(self):
        """Test generating text completion."""
        with patch('src.iqap.infrastructure.ai.providers.groq_provider.Groq') as MockGroq:
            mock_client = Mock()
            mock_response = Mock()
            mock_response.choices = [Mock()]
            mock_response.choices[0].message.content = "This is a completion"
            # Use regular Mock, not AsyncMock - the Groq client method is synchronous
            mock_client.chat.completions.create = Mock(return_value=mock_response)
            MockGroq.return_value = mock_client
            
            provider = GroqProvider(
                api_key="test-key",
                model="mixtral-8x7b-32768"
            )
            
            completion = await provider.generate_completion("Test prompt")
            
            assert completion == "This is a completion"


class TestBaseLLMProvider:
    """Test Base LLM Provider logic."""
    
    @pytest.mark.asyncio
    async def test_parse_llm_response_success(self):
        """Test parsing successful LLM response."""
        provider = MockLLMProvider()
        
        raw_response = '''
        ```json
        {
            "steps": [
                {"action": "goto", "url": "https://example.com"}
            ]
        }
        ```
        '''
        
        response = provider._parse_llm_response(
            raw_response=raw_response,
            provider_name="Test",
            model_name="test-model",
            tokens_used=50
        )
        
        assert isinstance(response, LLMResponse)
        assert len(response.steps) == 1
        assert response.provider == "Test"
        assert response.model == "test-model"
        assert response.tokens_used == 50

    def test_parse_llm_response_single_step_object(self):
        """Models that mirror per-step format emit one object; coerce to steps array."""
        provider = MockLLMProvider()
        raw_response = (
            '{"action": "goto", "url": "https://www.saucedemo.com/", '
            '"description": "Open Sauce Demo"}'
        )
        response = provider._parse_llm_response(
            raw_response=raw_response,
            provider_name="Bedrock",
            model_name="claude",
            tokens_used=10,
        )
        assert len(response.steps) == 1
        assert response.steps[0]["action"] == "goto"

    def test_parse_llm_response_test_cases_camel_case_steps(self):
        provider = MockLLMProvider()
        raw_response = """
        {"testCases": [{"name": "Login", "type": "positive", "description": "x",
          "Steps": [{"action": "goto", "url": "https://example.com", "description": "Open"}]}]}
        """
        response = provider._parse_llm_response(
            raw_response=raw_response,
            provider_name="Test",
            model_name="test-model",
        )
        assert len(response.steps) == 1
        assert response.steps[0]["action"] == "goto"
    
    @pytest.mark.asyncio
    async def test_parse_llm_response_invalid_json(self):
        """Test parsing invalid JSON response."""
        provider = MockLLMProvider()
        
        raw_response = "This is not JSON"
        
        response = provider._parse_llm_response(
            raw_response=raw_response,
            provider_name="Test",
            model_name="test-model"
        )
        
        # Should return empty steps on parse error
        assert isinstance(response, LLMResponse)
        assert len(response.steps) == 0


class TestPrompts:
    """Test prompt generation."""
    
    def test_create_system_prompt(self):
        """Test system prompt creation."""
        from src.iqap.infrastructure.ai.prompts import TestGenerationPrompts
        
        prompt = TestGenerationPrompts.create_system_prompt()
        
        assert "goto" in prompt
        assert "click" in prompt
        assert "type" in prompt
        assert "assert" in prompt
    
    def test_create_system_prompt_with_elements(self):
        """Test system prompt with page elements."""
        from src.iqap.infrastructure.ai.prompts import TestGenerationPrompts
        
        page_elements = {
            "title": "Test Page",
            "url": "https://example.com",
            "elements": [
                {
                    "tag": "button",
                    "text": "Login",
                    "attributes": {"id": "login-btn"}
                }
            ]
        }
        
        prompt = TestGenerationPrompts.create_system_prompt(page_elements)
        
        assert "Test Page" in prompt
        assert "Login" in prompt
    
    def test_extract_json_from_response(self):
        """Test JSON extraction from response."""
        from src.iqap.infrastructure.ai.prompts import TestGenerationPrompts
        
        # Test with code blocks
        response = '```json\n{"steps": []}\n```'
        extracted = TestGenerationPrompts.extract_json_from_response(response)
        assert '{"steps": []}' in extracted
        
        # Test without code blocks
        response = 'Some text {"steps": []} more text'
        extracted = TestGenerationPrompts.extract_json_from_response(response)
        assert '{"steps": []}' in extracted
        
        # Test with no JSON
        response = 'No JSON here'
        extracted = TestGenerationPrompts.extract_json_from_response(response)
        assert extracted == "{}"


# Pytest configuration
if __name__ == "__main__":
    pytest.main([__file__, "-v"])

