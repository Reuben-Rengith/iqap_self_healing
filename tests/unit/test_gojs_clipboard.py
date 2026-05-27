from unittest.mock import MagicMock

from src.iqap.infrastructure.automation.gojs_clipboard import (
    classify_clipboard_combo,
    normalize_key_combo,
    try_gojs_clipboard_via_keyboard,
)


def test_classify_clipboard_combo():
    assert classify_clipboard_combo("Control+C") == "copy"
    assert classify_clipboard_combo("ctrl + v") == "paste"
    assert classify_clipboard_combo("Control+A") is None


def test_normalize_key_combo_strips_spaces():
    assert normalize_key_combo("Control + C") == "control+c"


def test_try_gojs_clipboard_returns_none_without_gojs():
    page = MagicMock()
    page.evaluate.return_value = False

    assert try_gojs_clipboard_via_keyboard(page, "Control+C") is None


def test_try_gojs_clipboard_copy_success():
    page = MagicMock()
    page.evaluate.side_effect = [
        True,
        {
            "success": True,
            "selectionCount": 3,
            "canPaste": True,
            "diagram": "main-canvas",
        },
    ]

    result = try_gojs_clipboard_via_keyboard(page, "Control+C")

    assert result is not None
    assert result["success"] is True
    assert result["operation"] == "copy"


def test_try_gojs_clipboard_copy_success_when_can_paste_false():
    page = MagicMock()
    page.evaluate.side_effect = [
        True,
        {
            "success": True,
            "selectionCount": 3,
            "canPaste": False,
            "diagram": "main-canvas",
        },
    ]

    result = try_gojs_clipboard_via_keyboard(page, "Control+C")

    assert result is not None
    assert result["success"] is True


def test_copy_selection_collapsed_message():
    from src.iqap.infrastructure.automation.gojs_clipboard import _clipboard_failure_message

    message = _clipboard_failure_message(
        "copy",
        {"error": "copy_selection_collapsed", "storedKeyCount": 3},
    )
    assert "multiselect collapsed" in message
    assert "3 nodes" in message


def test_try_gojs_clipboard_copy_failure_no_selection():
    page = MagicMock()
    page.evaluate.side_effect = [
        True,
        {"success": False, "error": "no_selection"},
    ]

    result = try_gojs_clipboard_via_keyboard(page, "Control+C")

    assert result is not None
    assert result["success"] is False
    assert "no nodes are selected" in result["message"]

