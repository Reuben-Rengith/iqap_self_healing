from src.iqap.infrastructure.ai.prompts.instruction_parser import (
    _expand_multi_item_instruction,
    parse_instructions_to_list,
)


def test_expand_multi_item_instruction_preserves_expanded_group_context():
    instruction = 'Select Product Code, Material Code, and Request Order inside the expanded "Product Table 1"'

    expanded = _expand_multi_item_instruction(instruction)

    assert expanded == [
        'Select Product Code inside the expanded "Product Table 1"',
        'Select Material Code inside the expanded "Product Table 1"',
        'Select Request Order inside the expanded "Product Table 1"',
    ]


def test_parse_instructions_to_list_preserves_context_for_all_expanded_items():
    instructions = '1. Select Product Code, Material Code, and Request Order inside the expanded "Product Table 1"'

    parsed = parse_instructions_to_list(instructions)

    assert parsed == [
        'Select Product Code inside the expanded "Product Table 1"',
        'Select Material Code inside the expanded "Product Table 1"',
        'Select Request Order inside the expanded "Product Table 1"',
    ]


def test_expand_multi_item_instruction_preserves_canvas_context():
    instruction = "Select Product Code, Material Code in canvas"

    expanded = _expand_multi_item_instruction(instruction)

    assert expanded == [
        "Select Product Code in canvas",
        "Select Material Code in canvas",
    ]
