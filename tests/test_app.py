from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

import ai_assistant as ai
import database as db


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DEFAULT_DB", tmp_path / "app.db")
    client = Mock(side_effect=AssertionError("Unexpected Gemini call"))
    monkeypatch.setattr(ai.genai, "Client", client)
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    assert not at.exception
    yield at
    client.assert_not_called()


def navigate(app, page):
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception
    assert app.header[0].value == page


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception


def test_navigation(app):
    assert [m.value for m in app.metric] == ["0"] * 5
    for page in app.sidebar.radio[0].options:
        navigate(app, page)


def test_demo_workflow(app):
    navigate(app, "New Experiment")
    click(app, "Load synthetic ELISA example")
    notes = app.text_area(key="new_original_notes").value
    click(app, "Analyse Notes")
    assert "equipment_ids" in app.warning[0].value
    navigate(app, "Dashboard")
    navigate(app, "New Experiment")
    assert "offline" in app.info[0].value
    for field in ("objective", "results_and_observations"):
        assert app.text_area(key="new_" + field).value in notes
    for step in app.text_area(key="new_procedure").value.splitlines():
        assert step in notes
    assert app.text_area(key="new_reagents").value.partition("|")[0].strip() in notes
    assert "450 nm" in notes and "0.82 for SIM-001 and 0.34 for SIM-002" in notes
    assert "Reagent lot number and equipment ID missing" in notes
    confirmed = app.text_area(key="new_deviations_from_sop")
    assert not confirmed.value
    confirmed.set_value("No deviations confirmed in this simulation.")
    app.text_area(key="new_equipment_ids").set_value("SIM-01")
    click(app, "Save draft")
    record, = db.list_records(db.DEFAULT_DB)
    assert record.original_notes == notes
    navigate(app, "Review and Approval")
    assert app.button[0].disabled
    navigate(app, "Experiment Records")
    app.text_area(key=str(record.experiment_id) + "reagents").set_value("Mock | LOT-1")
    app.text_input(key=str(record.experiment_id) + "editor").set_value("Alex")
    app.run()
    click(app, "Save changes")
    navigate(app, "Review and Approval")
    for action in ["Submit", "Review", "Approve"]:
        assert app.button[0].disabled
        app.text_input[0].set_value("Alex Example").run()
        click(app, action)
    assert not app.button
    navigate(app, "Audit Trail")
    assert len(app.dataframe[0].value) == 5
    navigate(app, "Dashboard")
    assert [m.value for m in app.metric] == ["1", "0", "0", "0", "1"]


def test_gemini_error_no_fallback(app, monkeypatch):
    monkeypatch.setattr(ai, "suggest_record", Mock(side_effect=ai.AssistantError("Configuration missing")))
    navigate(app, "New Experiment")
    click(app, "Load synthetic ELISA example")
    app.radio(key="new_mode").set_value("Gemini AI mode").run()
    click(app, "Analyse Notes")
    assert "missing" in app.error[0].value
    assert not app.text_area(key="new_objective").value


def test_sop_suggestion_requires_human_confirmation(app, monkeypatch):
    suggestion = ai.suggest_record(demo=True)
    suggestion.possible_sop_deviations = ["Check the missing lot entry."]
    monkeypatch.setattr(ai, "suggest_record", Mock(return_value=suggestion))
    navigate(app, "New Experiment")
    app.text_area(key="new_original_notes").set_value(ai.DEMO_NOTES)
    app.text_area(key="new_sop").set_value("Record the lot number.")
    app.radio(key="new_mode").set_value("Gemini AI mode")
    click(app, "Analyse Notes")
    assert any("human confirmation required" in item.value and "Check the missing lot entry."
               in item.value for item in app.text)
    field = app.text_area(key="new_deviations_from_sop")
    assert field.label == "Human-confirmed SOP deviations" and not field.value
    field.set_value("Confirmed documentation gap.").run()
    click(app, "Save draft")
    record, = db.list_records(db.DEFAULT_DB)
    assert record.deviations_from_sop == "Confirmed documentation gap."
    assert record.original_notes == ai.DEMO_NOTES
