from src.iqap.infrastructure.automation.playwright.actions.gojs_node_actions import GoJSClickNodeAction


def test_extract_parent_group_context_keeps_full_unquoted_expanded_name():
    action = GoJSClickNodeAction()

    description = "Select Product Code inside the expanded Product Material Table 1"

    assert action._extract_parent_group_context(description) == "Product Material Table 1"


def test_extract_parent_group_context_keeps_digits_in_group_name():
    action = GoJSClickNodeAction()

    description = "Select Request Order within the expanded Product Material Table 2"

    assert action._extract_parent_group_context(description) == "Product Material Table 2"
