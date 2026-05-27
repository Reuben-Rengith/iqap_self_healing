"""Tests for natural-language selector overrides (inspector vs AG-Grid)."""
import pytest

from src.iqap.infrastructure.ai.providers.base_provider import (
    apply_natural_language_selector_override,
    _is_ag_grid_row_dialog_context,
)
from src.iqap.infrastructure.ai.utils.selector_validator import (
    get_input_field_selector_for_context,
)

FIELD_INPUT = "[data-test-id='field-input']"
CH_PROD_AG = "[data-test-id='ag-grid-row-form-CH_PROD']"
CH_PCODE_AG = "[data-test-id='ag-grid-row-form-CH_PCODE']"


class TestAgGridContextDetection:
    def test_modelling_name_field_is_not_ag_grid(self):
        assert not _is_ag_grid_row_dialog_context("Type CH_MAT in Name field")

    def test_modelling_ch_pcode_in_name_field_is_not_ag_grid(self):
        assert not _is_ag_grid_row_dialog_context("Type CH_PCODE in Name field")

    def test_manage_data_product_field_is_ag_grid(self):
        assert _is_ag_grid_row_dialog_context(
            "Type CH_PROD in the product name field in the popup"
        )


class TestApplyNaturalLanguageSelectorOverride:
    def test_modelling_name_field_keeps_field_input(self):
        result = apply_natural_language_selector_override(
            "Type CH_MAT in Name field",
            FIELD_INPUT,
            value="CH_MAT",
        )
        assert result == FIELD_INPUT

    def test_modelling_ch_pcode_keeps_field_input(self):
        result = apply_natural_language_selector_override(
            "Type CH_PCODE in Name field",
            FIELD_INPUT,
            value="CH_PCODE",
        )
        assert result == FIELD_INPUT

    def test_modelling_kf_price_keeps_field_input(self):
        result = apply_natural_language_selector_override(
            "Type KF_PRICE in Name field",
            FIELD_INPUT,
            value="KF_PRICE",
        )
        assert result == FIELD_INPUT

    def test_ag_grid_product_name_uses_ch_prod(self):
        result = apply_natural_language_selector_override(
            "Type CH_PROD in the product name field in the popup",
            FIELD_INPUT,
            value="CH_PROD",
        )
        assert result == CH_PROD_AG

    def test_ag_grid_value_fix_from_field_input(self):
        result = apply_natural_language_selector_override(
            "Enter price in price field in Manage Data add row dialog",
            FIELD_INPUT,
            value="KF_PRICE",
        )
        assert "ag-grid-row-form-KF_PRICE" in result

    def test_existing_ag_grid_selector_not_overridden(self):
        result = apply_natural_language_selector_override(
            "Type CH_PCODE in product code field",
            CH_PCODE_AG,
            value="CH_PCODE",
        )
        assert result == CH_PCODE_AG

    def test_input_function_dropdown_not_mapped_to_inspector_expand_btn(self):
        result = apply_natural_language_selector_override(
            "Click on the 'Input Function' dropdown button in expander",
            "[data-test-id='expand-btn']",
        )
        assert result == "text=Input Function"


class TestGetInputFieldSelectorForContext:
    def test_modelling_name_field_returns_field_input(self):
        assert get_input_field_selector_for_context("Type CH_MAT in Name field") == FIELD_INPUT

    def test_modelling_ch_pcode_returns_field_input(self):
        assert (
            get_input_field_selector_for_context("Type CH_PCODE in Name field")
            == FIELD_INPUT
        )

    def test_ag_grid_product_code_returns_ag_grid_selector(self):
        sel = get_input_field_selector_for_context(
            "Type CH_PCODE in product code field in Manage Data"
        )
        assert sel == CH_PCODE_AG
