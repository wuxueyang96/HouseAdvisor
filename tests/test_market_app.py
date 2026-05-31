"""Smoke tests for the optional Streamlit UI module."""

import importlib

import pytest

pytest.importorskip("matplotlib")
pytest.importorskip("numpy")
pytest.importorskip("pandas")
pytest.importorskip("pydantic")
pytest.importorskip("yaml")


def test_streamlit_app_importable_without_running_ui():
    module = importlib.import_module("house_advisor.market_app")

    assert callable(module.main)
    assert callable(module.run_analysis_from_paths)
    assert "listings" in module.UPLOAD_SPECS
