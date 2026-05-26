"""
Unit Tests for Playwright Actions

Tests all 38 action classes in isolation.
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
import numpy as np

from src.iqap.infrastructure.automation.playwright.actions import (
    GotoAction, ReloadAction, BackAction, ForwardAction,
    ClickAction, DoubleClickAction, RightClickAction, HoverAction,
    TypeAction, ClearAction, PressKeyAction,
    WaitAction, WaitTimeAction,
    AssertAction, AssertTextAction, AssertUrlAction,
    SubmitFormAction, SelectAction,
    ScrollAction, GetTextAction,
    NewTabAction, CloseTabAction, ExecuteScriptAction
)
from src.iqap.infrastructure.automation.interfaces import ActionResult


class TestNavigationActions:
    """Test navigation actions."""
    
    def test_goto_action_success(self):
        """Test successful navigation."""
        action = GotoAction()
        mock_page = Mock()
        
        result = action.execute(
            mock_page,
            url="https://example.com",
            timeout=30000
        )
        
        assert result.success
        assert "example.com" in result.message
        mock_page.goto.assert_called_once()
    
    def test_goto_action_missing_url(self):
        """Test goto without URL raises error."""
        action = GotoAction()
        mock_page = Mock()
        
        with pytest.raises(ValueError, match="url"):
            action.execute(mock_page)
    
    def test_reload_action(self):
        """Test page reload."""
        action = ReloadAction()
        mock_page = Mock()
        mock_page.url = "https://example.com"
        
        result = action.execute(mock_page)
        
        assert result.success
        mock_page.reload.assert_called_once()
    
    def test_back_action(self):
        """Test navigation back."""
        action = BackAction()
        mock_page = Mock()
        mock_page.url = "https://example.com/previous"
        
        result = action.execute(mock_page)
        
        assert result.success
        mock_page.go_back.assert_called_once()
    
    def test_forward_action(self):
        """Test navigation forward."""
        action = ForwardAction()
        mock_page = Mock()
        mock_page.url = "https://example.com/next"
        
        result = action.execute(mock_page)
        
        assert result.success
        mock_page.go_forward.assert_called_once()


class TestClickActions:
    """Test click actions."""
    
    def test_click_action_success(self):
        """Test successful click."""
        action = ClickAction()
        mock_page = Mock()
        
        result = action.execute(
            mock_page,
            selector="#button",
            timeout=30000
        )
        
        assert result.success
        assert "button" in result.message.lower()
        mock_page.click.assert_called_once()
    
    def test_click_action_missing_selector(self):
        """Test click without selector raises error."""
        action = ClickAction()
        mock_page = Mock()
        
        with pytest.raises(ValueError, match="selector"):
            action.execute(mock_page)
    
    def test_double_click_action(self):
        """Test double click."""
        action = DoubleClickAction()
        mock_page = Mock()
        
        result = action.execute(mock_page, selector="#item")
        
        assert result.success
        mock_page.dblclick.assert_called_once()
    
    def test_right_click_action(self):
        """Test right click."""
        action = RightClickAction()
        mock_page = Mock()
        
        result = action.execute(mock_page, selector="#menu")
        
        assert result.success
        mock_page.click.assert_called_once_with("#menu", button="right", timeout=10000)
    
    def test_hover_action(self):
        """Test hover."""
        action = HoverAction()
        mock_page = Mock()
        
        result = action.execute(mock_page, selector=".tooltip")
        
        assert result.success
        mock_page.hover.assert_called_once()


class TestInputActions:
    """Test input actions."""
    
    def test_type_action_success(self):
        """Test typing text."""
        action = TypeAction()
        mock_page = Mock()
        mock_locator = Mock()
        mock_locator_first = Mock()
        mock_locator.first = mock_locator_first
        mock_page.locator.return_value = mock_locator
        mock_element = Mock()
        mock_element.evaluate.side_effect = [
            "input",
            "text",
            "",
            "",
            "",
            "Hello World",
        ]
        mock_page.query_selector.return_value = mock_element
        
        with patch.object(action, "_is_dialog_visible", return_value=False), patch.object(
            action, "_is_handsontable_cell", return_value=False
        ):
            result = action.execute(
                mock_page,
                selector="#input",
                value="Hello World"
            )
        
        assert result.success
        mock_page.click.assert_called_once_with("#input", timeout=5000)
        mock_page.type.assert_called_once_with("#input", "Hello World", delay=50)

    def test_type_action_strict_verify_failure_when_value_not_written(self):
        """Test healed typing fails when verification shows the field stayed empty."""
        action = TypeAction()
        mock_page = Mock()
        mock_locator = Mock()
        mock_locator_first = Mock()
        mock_locator.first = mock_locator_first
        mock_page.locator.return_value = mock_locator
        mock_element = Mock()
        mock_element.evaluate.side_effect = [
            "input",
            "text",
            "",
            "",
            "",
            "",
        ]
        mock_page.query_selector.return_value = mock_element

        with patch.object(action, "_is_dialog_visible", return_value=False), patch.object(
            action, "_is_handsontable_cell", return_value=False
        ):
            result = action.execute(
                mock_page,
                selector="#query-input",
                value="select * from users",
                strict_verify_input=True,
            )

        assert not result.success
        assert "field remained empty" in result.message.lower()
        mock_page.click.assert_called_once_with("#query-input", timeout=5000)
        mock_page.type.assert_called_once_with("#query-input", "select * from users", delay=50)

    def test_type_action_uses_code_editor_fallback_for_query_steps(self):
        """Test query-writing steps trigger code editor fallback when selector typing fails."""
        action = TypeAction()
        mock_page = Mock()
        mock_locator = Mock()
        mock_locator_first = Mock()
        mock_locator.first = mock_locator_first
        mock_page.locator.return_value = mock_locator
        mock_page.wait_for_selector.side_effect = Exception("Timeout 30000ms")

        with patch.object(action, "_is_dialog_visible", return_value=False), patch.object(
            action, "_find_and_type_into_code_editor", return_value=True
        ) as mock_editor_fallback:
            result = action.execute(
                mock_page,
                selector="#query-editor",
                value="select * from users",
                description="Write query in SQL editor",
            )

        assert result.success
        assert "code editor" in result.message.lower()
        mock_editor_fallback.assert_called_once_with(mock_page, "select * from users")

    def test_find_and_type_into_monaco_uses_real_click_and_api_write(self):
        """Test Monaco editors use a real click target and Monaco API write when available."""
        action = TypeAction()
        mock_page = Mock()
        mock_page.mouse = Mock()
        mock_page.keyboard = Mock()
        mock_page.evaluate.side_effect = [
            {
                "found": True,
                "type": "monaco",
                "selector": "monaco-view-lines",
                "clickTarget": {"x": 140, "y": 90},
            },
            {"success": True, "method": "editor.setValue"},
            {
                "matched": True,
                "matched_source": "monaco-model-0",
                "actual_preview": "select * from users",
            },
        ]

        result = action._find_and_type_into_code_editor(mock_page, "select * from users")

        assert result is True
        mock_page.mouse.click.assert_called_once_with(140, 90)
        mock_page.keyboard.type.assert_not_called()

    def test_type_action_routes_monaco_div_to_editor_flow(self):
        """Test Monaco container selectors bypass normal page.type/page.fill logic."""
        action = TypeAction()
        mock_page = Mock()
        mock_locator = Mock()
        mock_locator_first = Mock()
        mock_locator.first = mock_locator_first
        mock_page.locator.return_value = mock_locator
        mock_element = Mock()
        mock_element.evaluate.side_effect = [
            "div",   # tagName
            "",      # aria-label
            "",      # placeholder
        ]
        mock_page.query_selector.return_value = mock_element

        with patch.object(action, "_is_dialog_visible", return_value=False), patch.object(
            action, "_is_handsontable_cell", return_value=False
        ), patch.object(
            action, "_is_code_editor_element", return_value=True
        ), patch.object(
            action, "_find_and_type_into_code_editor", return_value=True
        ) as mock_editor_flow:
            result = action.execute(
                mock_page,
                selector=".monaco-scrollable-element.editor-scrollable",
                value="WHERE (CH_MATC != 'M1001')",
                description="Write query in SQL editor",
            )

        assert result.success
        assert "code editor" in result.message.lower()
        mock_editor_flow.assert_called_once_with(mock_page, "WHERE (CH_MATC != 'M1001')", 50)
        mock_page.type.assert_not_called()
        mock_page.fill.assert_not_called()

    def test_code_editor_context_is_not_triggered_for_plain_form_field(self):
        """Test normal form-field typing is not misclassified as code-editor typing."""
        action = TypeAction()

        assert action._is_code_editor_context("Enter product code in product field", "#product-code") is False
    
    def test_type_action_missing_parameters(self):
        """Test type without required parameters."""
        action = TypeAction()
        mock_page = Mock()
        
        with pytest.raises(ValueError, match="selector"):
            action.execute(mock_page, value="test")
        
        with pytest.raises(ValueError, match="value"):
            action.execute(mock_page, selector="#input")
    
    def test_clear_action(self):
        """Test clearing input."""
        action = ClearAction()
        mock_page = Mock()
        
        result = action.execute(mock_page, selector="#input")
        
        assert result.success
        mock_page.fill.assert_called_once_with("#input", "", timeout=30000)
    
    def test_press_key_action(self):
        """Test pressing key."""
        action = PressKeyAction()
        mock_page = Mock()
        mock_keyboard = Mock()
        mock_page.keyboard = mock_keyboard
        
        result = action.execute(mock_page, key="Enter")
        
        assert result.success
        mock_keyboard.press.assert_called_once_with("Enter")


class TestWaitActions:
    """Test wait actions."""
    
    def test_wait_action(self):
        """Test waiting for element."""
        action = WaitAction()
        mock_page = Mock()
        mock_page.wait_for_selector = Mock(return_value=Mock())
        
        result = action.execute(mock_page, selector="#element")
        
        assert result.success
        mock_page.wait_for_selector.assert_called_once()
    
    def test_wait_time_action(self):
        """Test waiting for time."""
        action = WaitTimeAction()
        mock_page = Mock()
        
        with patch('time.sleep'):
            result = action.execute(mock_page, duration=1000)
        
        assert result.success
        assert "1000" in result.message


class TestAssertionActions:
    """Test assertion actions."""
    
    def test_assert_action_success(self):
        """Test assertion passes when element exists."""
        action = AssertAction()
        mock_page = Mock()
        mock_element = Mock()
        mock_page.wait_for_selector = Mock(return_value=mock_element)
        
        result = action.execute(mock_page, selector="#button")
        
        assert result.success
    
    def test_assert_text_action(self):
        """Test text assertion."""
        action = AssertTextAction()
        mock_page = Mock()
        mock_element = Mock()
        mock_element.text_content = Mock(return_value="Expected Text")
        mock_page.wait_for_selector = Mock(return_value=mock_element)
        
        result = action.execute(
            mock_page,
            selector="#element",
            text="Expected"
        )
        
        assert result.success
    
    def test_assert_url_action(self):
        """Test URL assertion."""
        action = AssertUrlAction()
        mock_page = Mock()
        mock_page.url = "https://example.com/dashboard"
        
        result = action.execute(mock_page, value="/dashboard")
        
        assert result.success


class TestFormActions:
    """Test form actions."""
    
    def test_submit_form_action(self):
        """Test form submission."""
        action = SubmitFormAction()
        mock_page = Mock()
        mock_form = Mock()
        mock_submit = Mock()
        mock_form.query_selector = Mock(return_value=mock_submit)
        mock_page.wait_for_selector = Mock(return_value=mock_form)
        
        result = action.execute(mock_page, selector="form")
        
        assert result.success
    
    def test_select_action(self):
        """Test option selection."""
        action = SelectAction()
        mock_page = Mock()
        
        result = action.execute(
            mock_page,
            selector="select",
            value="option1"
        )
        
        assert result.success
        mock_page.select_option.assert_called_once()


class TestScrollActions:
    """Test scroll actions."""
    
    def test_scroll_action(self):
        """Test scrolling to element."""
        action = ScrollAction()
        mock_page = Mock()
        mock_element = Mock()
        mock_element.scroll_into_view_if_needed = Mock()
        mock_page.wait_for_selector = Mock(return_value=mock_element)
        
        with patch('time.sleep'):
            result = action.execute(mock_page, selector="#element")
        
        assert result.success


class TestExtractionActions:
    """Test data extraction actions."""
    
    def test_get_text_action(self):
        """Test text extraction."""
        action = GetTextAction()
        mock_page = Mock()
        mock_element = Mock()
        mock_element.text_content = Mock(return_value="Sample Text")
        mock_page.wait_for_selector = Mock(return_value=mock_element)
        
        result = action.execute(mock_page, selector="#text")
        
        assert result.success
        assert result.data["text"] == "Sample Text"


class TestTabActions:
    """Test tab management actions."""
    
    def test_new_tab_action(self):
        """Test opening new tab."""
        action = NewTabAction()
        mock_page = Mock()
        mock_context = Mock()
        mock_new_page = Mock()
        mock_context.new_page = Mock(return_value=mock_new_page)
        mock_context.pages = [mock_page, mock_new_page]
        mock_page.context = mock_context
        
        result = action.execute(mock_page, url="https://example.com")
        
        assert result.success
        mock_context.new_page.assert_called_once()
    
    def test_close_tab_action(self):
        """Test closing tab."""
        action = CloseTabAction()
        mock_page = Mock()
        mock_context = Mock()
        mock_context.pages = [mock_page]
        mock_page.context = mock_context
        
        result = action.execute(mock_page)
        
        assert result.success
        mock_page.close.assert_called_once()


class TestScriptActions:
    """Test script execution actions."""
    
    def test_execute_script_action(self):
        """Test JavaScript execution."""
        action = ExecuteScriptAction()
        mock_page = Mock()
        mock_page.evaluate = Mock(return_value="result")
        
        result = action.execute(
            mock_page,
            script="return document.title"
        )
        
        assert result.success
        mock_page.evaluate.assert_called_once()


# Pytest configuration
if __name__ == "__main__":
    pytest.main([__file__, "-v"])

