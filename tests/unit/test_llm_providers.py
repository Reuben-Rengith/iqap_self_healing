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

    def test_normalize_keyboard_shortcut_steps_rewrites_copy_toolbar_click(self):
        provider = MockLLMProvider()

        steps = [{
            "action": "click",
            "selector": "[data-test-id='copy-btn']",
            "description": "Click Copy button",
        }]

        normalized = provider._normalize_keyboard_shortcut_steps(
            steps,
            user_prompt="Select the nodes and press Ctrl+C to copy them.",
        )

        assert normalized[0]["action"] == "press_key_combination"
        assert normalized[0]["keys"] == "Control+C"
        assert normalized[0]["value"] == "Control+C"
        assert normalized[0]["description"] == "Press Ctrl+C to copy the current selection"
        assert "selector" not in normalized[0]

    def test_normalize_keyboard_shortcut_steps_rewrites_paste_toolbar_click(self):
        provider = MockLLMProvider()

        steps = [{
            "action": "click",
            "selector": "[data-test-id='paste-btn']",
            "description": "Click Paste button",
        }]

        normalized = provider._normalize_keyboard_shortcut_steps(
            steps,
            user_prompt='Click "Query Elements" and press Ctrl+V to paste.',
        )

        assert normalized[0]["action"] == "press_key_combination"
        assert normalized[0]["keys"] == "Control+V"
        assert normalized[0]["value"] == "Control+V"
        assert normalized[0]["description"] == "Press Ctrl+V to paste the current selection"
        assert "selector" not in normalized[0]

    def test_normalize_keyboard_shortcut_steps_keeps_real_copy_button_click(self):
        provider = MockLLMProvider()

        steps = [{
            "action": "click",
            "selector": "[data-test-id='copy-btn']",
            "description": "Click Copy button",
        }]

        normalized = provider._normalize_keyboard_shortcut_steps(
            steps,
            user_prompt="Click the Copy button in the toolbar.",
        )

        assert normalized == steps

    def test_normalize_keyboard_shortcut_steps_rewrites_copy_toolbar_click_for_natural_copy_intent(self):
        provider = MockLLMProvider()

        steps = [{
            "action": "click",
            "selector": "[data-test-id='copy-btn']",
            "description": "Click Copy button",
        }]

        normalized = provider._normalize_keyboard_shortcut_steps(
            steps,
            user_prompt="Copy the selected nodes into Query Elements.",
        )

        assert normalized[0]["action"] == "press_key_combination"
        assert normalized[0]["keys"] == "Control+C"
        assert normalized[0]["description"] == "Copy the current selection"

    def test_normalize_keyboard_shortcut_steps_rewrites_paste_toolbar_click_for_natural_paste_intent(self):
        provider = MockLLMProvider()

        steps = [{
            "action": "click",
            "selector": "[data-test-id='paste-btn']",
            "description": "Click Paste button",
        }]

        normalized = provider._normalize_keyboard_shortcut_steps(
            steps,
            user_prompt="Paste the copied nodes into Query Elements.",
        )

        assert normalized[0]["action"] == "press_key_combination"
        assert normalized[0]["keys"] == "Control+V"
        assert normalized[0]["description"] == "Paste the current selection"

    def test_normalize_gojs_selection_steps_makes_expanded_group_sequence_consistent(self):
        provider = MockLLMProvider()

        steps = [
            {
                "action": "click",
                "selector": "[title='Product Code']",
                "description": "Select Product Code",
            },
            {
                "action": "gojs_click",
                "description": 'Select Material Code inside the expanded "Product Table 1"',
            },
            {
                "action": "gojs_click",
                "description": 'Select Request Order inside the expanded "Product Table 1"',
            },
        ]

        normalized = provider._normalize_gojs_selection_steps(steps)

        assert normalized[0]["action"] == "gojs_click"
        assert normalized[0]["node_identifier"] == "Product Code"
        assert 'Product Table 1' in normalized[0]["description"]
        assert "selector" not in normalized[0]

        assert normalized[1]["action"] == "gojs_click"
        assert normalized[1]["node_identifier"] == "Material Code"
        assert normalized[1]["selection_mode"] == "add"

        assert normalized[2]["action"] == "gojs_click"
        assert normalized[2]["node_identifier"] == "Request Order"
        assert normalized[2]["selection_mode"] == "add"

    def test_normalize_gojs_selection_steps_uses_prior_expand_step(self):
        provider = MockLLMProvider()

        steps = [
            {
                "action": "gojs_click",
                "click_type": "double",
                "node_identifier": "Product Material Table 1",
                "description": "Double click Product Material Table 1 to expand in canvas",
            },
            {
                "action": "click",
                "selector": '[title="Product Code"]',
                "description": "Select Product Code",
            },
        ]

        normalized = provider._normalize_gojs_selection_steps(steps)

        assert normalized[1]["action"] == "gojs_click"
        assert normalized[1]["node_identifier"] == "Product Code"
        assert normalized[1]["description"] == "Select Product Code"
        assert "Product Material Table 1" in (normalized[1].get("expanded_group_context") or "")
        assert "selector" not in normalized[1]

    def test_normalize_skips_prerequisite_login_row_click(self):
        provider = MockLLMProvider()

        steps = [
            {
                "action": "click",
                "selector": '[title="row with iQAP"]',
                "description": "Click row with iQAP",
                "is_prerequisite": True,
            },
            {
                "action": "gojs_click",
                "description": 'Select Product Code inside the expanded "Product Material Table 1"',
            },
        ]

        normalized = provider._normalize_gojs_selection_steps(steps)

        assert normalized[0]["action"] == "click"
        assert normalized[0].get("selector")
        assert normalized[1]["action"] == "gojs_click"

    def test_infer_multiselect_selection_modes_marks_second_and_third_steps_add(self):
        from src.iqap.infrastructure.ai.utils.gojs_step_normalizer import infer_multiselect_selection_modes

        steps = [
            {"action": "gojs_click", "node_identifier": "Product Code", "description": "Select Product Code"},
            {
                "action": "gojs_click",
                "node_identifier": "Material Code",
                "description": 'Select Material Code inside the expanded "Product Material Table 1"',
            },
            {
                "action": "gojs_click",
                "node_identifier": "Request Order",
                "description": 'Select Request Order inside the expanded "Product Material Table 1"',
            },
        ]

        normalized = infer_multiselect_selection_modes(steps)

        assert "selection_mode" not in normalized[0]
        assert normalized[1]["selection_mode"] == "add"
        assert normalized[2]["selection_mode"] == "add"

    def test_infer_multiselect_treats_trailing_to_in_group_name_as_same_group(self):
        from src.iqap.infrastructure.ai.utils.gojs_step_normalizer import infer_multiselect_selection_modes

        steps = [
            {
                "action": "gojs_click",
                "node_identifier": "Product Code",
                "description": (
                    "Select Product Code inside the expanded Product Material Table 1 "
                    "to copy all three elements"
                ),
            },
            {
                "action": "gojs_click",
                "node_identifier": "Material Code",
                "description": 'Select Material Code inside the expanded "Product Material Table 1"',
            },
            {
                "action": "gojs_click",
                "node_identifier": "Request Order",
                "description": 'Select Request Order inside the expanded "Product Material Table 1"',
            },
        ]

        normalized = infer_multiselect_selection_modes(steps)

        assert "selection_mode" not in normalized[0]
        assert normalized[1]["selection_mode"] == "add"
        assert normalized[2]["selection_mode"] == "add"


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


class TestGenerationModeDetection:
    """Prescriptive vs exploratory mode from natural-language instructions."""

    def test_vague_login_goal_is_exploratory(self):
        from src.iqap.infrastructure.ai.prompts import TestGenerationPrompts

        mode = TestGenerationPrompts._detect_generation_mode("Check the login page")
        assert mode == "exploratory"

    def test_explicit_credentials_is_prescriptive(self):
        from src.iqap.infrastructure.ai.prompts import TestGenerationPrompts

        mode = TestGenerationPrompts._detect_generation_mode(
            "Enter username as standard_user and password as secret_sauce then click login"
        )
        assert mode == "prescriptive"

    def test_parse_exploratory_keeps_all_test_cases(self):
        provider = MockLLMProvider()
        raw_response = """
        {
          "test_cases": [
            {"name": "Valid login", "type": "positive", "description": "happy path",
             "steps": [{"action": "goto", "url": "https://example.com", "description": "Open"}]},
            {"name": "Wrong password", "type": "negative", "description": "bad pass",
             "steps": [{"action": "goto", "url": "https://example.com", "description": "Open"}]}
          ]
        }
        """
        response = provider._parse_llm_response(
            raw_response=raw_response,
            provider_name="Test",
            model_name="test-model",
            user_prompt="Check the login page",
        )
        groups = {step["test_case_group"] for step in response.steps}
        assert len(groups) == 2


# Pytest configuration
if __name__ == "__main__":
    pytest.main([__file__, "-v"])

