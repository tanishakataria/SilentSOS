"""Headless smoke tests of the Streamlit dashboard (uses Streamlit's AppTest, no browser needed)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _app():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def _button(at, label_part):
    return next(b for b in at.button if label_part in b.label)


def test_app_loads_and_labels_simulation():
    at = _app()
    assert any("SIMULATED" in m.value for m in at.markdown)
    assert len(at.tabs) == 5

def test_activate_runs_selected_scenario():
    at = _app()
    at.selectbox[0].select("S03").run()
    _button(at, "Activate").click().run()
    assert not at.exception
    assert at.session_state["result"].terminal_status.value == "ESCALATED"

def test_every_approach_can_be_run_from_ui():
    at = _app()
    for choice in ["A_RULE_BASED", "B_SINGLE_AGENT", "C_MULTI_AGENT"]:
        at.radio[0].set_value(choice).run()
        _button(at, "Activate").click().run()
        assert not at.exception
        assert at.session_state["result"].approach.startswith(choice[0])

def test_cancel_button_cancels_and_reset_clears():
    at = _app()
    _button(at, "Cancel SOS").click().run()
    assert not at.exception
    assert at.session_state["result"].terminal_status.value == "CANCELLED"
    _button(at, "Reset").click().run()
    assert at.session_state["result"] is None

def test_unconfirmed_cancel_from_ui_is_rejected():
    at = _app()
    at.checkbox[0].set_value(False).run()
    _button(at, "Cancel SOS").click().run()
    assert at.session_state["result"].terminal_status.value == "COMPLETED_ACKNOWLEDGED"

def test_retry_limit_override_from_ui():
    at = _app()
    at.selectbox[0].select("S03").run()
    at.number_input[0].set_value(1).run()
    _button(at, "Activate").click().run()
    assert at.session_state["result"].retry_count == 1

def test_evaluation_tab_shows_existing_results_without_error():
    at = _app()          # reads data/results/*.csv if they exist; must not crash either way
    assert not at.exception
