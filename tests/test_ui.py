"""Streamlit interface smoke tests using Streamlit's AppTest harness (no browser needed)."""
import pytest
from streamlit.testing.v1 import AppTest

from pathlib import Path

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _btn(at, text):
    return next(b for b in at.button if text in b.label)

PAGE_LIST = ["Dashboard", "Create Startup Profile", "Market Research", "Funding Advisor", "Pitch Deck Generator",
             "Agent Activity Monitor", "Workflow Visualisation", "Memory Management", "Reports and Downloads",
             "About Project"]


@pytest.mark.parametrize("page", PAGE_LIST)
def test_every_page_renders_without_exception(page):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, [e.value for e in at.exception]


def test_invalid_form_shows_validation_errors():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Create Startup Profile").run()
    _btn(at, "Validate and run").click().run()          # empty form -> must be rejected
    assert not at.exception
    assert any("fix the following" in e.value for e in at.error)


def test_sample_profile_runs_workflow_in_ui():
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.sidebar.radio[0].set_value("Create Startup Profile").run()
    _btn(at, "Load sample").click().run()
    _btn(at, "Validate and run").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("completed" in s.value for s in at.success)
