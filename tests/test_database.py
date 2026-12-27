import json
import sqlite3
from datetime import datetime, UTC
from pathlib import Path

import pytest

import database as db
from models import ExperimentRecord


@pytest.fixture
def path(tmp_path):
    file = tmp_path / "test.db"
    db.init_db(file)
    return file


@pytest.fixture
def draft(path):
    file = Path(__file__).resolve().parents[1] / "data" / "example_elisa.json"
    record = ExperimentRecord.model_validate_json(file.read_text(encoding="utf-8"))
    return db.create_draft(record, "author", path)


@pytest.fixture
def ready(path, draft):
    return db.update_draft(draft.experiment_id, {
        "equipment_ids": ["SIM-1"],
        "reagents": [{"name": "Mock", "lot_number": "SIM-2"}],
    }, "author", path)


def test_persistence_and_listing(path, draft):
    db.init_db(path)
    assert db.get_record(str(draft.experiment_id), path) == draft
    assert db.get_record("missing", path) is None
    other = db.create_draft(ExperimentRecord(), "author", path)
    assert db.list_records(path) == [other, draft]
    assert len(db.get_audit_history(other.experiment_id, path)) == 1
    with pytest.raises(sqlite3.IntegrityError):
        db.create_draft(draft, "author", path)
    assert len(db.get_audit_history(draft.experiment_id, path)) == 1


def test_missing_metadata(path, draft):
    with pytest.raises(ValueError) as error:
        db.submit_record(draft.experiment_id, "author", path)
    for field in ("equipment_ids", "reagents[0].lot_number"):
        assert field in str(error.value)
    assert db.get_record(draft.experiment_id, path) == draft
    assert len(db.get_audit_history(draft.experiment_id, path)) == 1


def test_notes_and_protected_fields(path):
    key = db.create_draft(ExperimentRecord(), "author", path).experiment_id
    notes = "  Author's notes\r\n  "
    db.update_draft(key, {"original_notes": notes}, "author", path)
    db.update_draft(key, {"ai_summary": "Summary"}, "ai", path)
    for field in ("original_notes", "status", "experiment_id", "created_at", "updated_at"):
        with pytest.raises(ValueError):
            db.update_draft(key, {field: "Approved"}, "author", path)
    assert db.get_record(key, path).original_notes == notes
    assert len(db.get_audit_history(key, path)) == 3


def test_workflow_and_audit(path, ready):
    key = ready.experiment_id
    reviewer, approver = "human:lee", "human:sam"
    with pytest.raises(ValueError):
        db.review_record(key, reviewer, path)
    db.submit_record(key, "author", path)
    with pytest.raises(ValueError):
        db.submit_record(key, "author", path)
    with pytest.raises(ValueError):
        db.approve_record(key, approver, path)
    db.review_record(key, reviewer, path)
    approved = db.approve_record(key, approver, path)
    for operation in (db.submit_record, db.review_record, db.approve_record):
        with pytest.raises(ValueError):
            operation(key, approver, path)
    with pytest.raises(ValueError):
        db.update_draft(key, {"title": "changed"}, approver, path)
    assert db.get_record(key, path) == approved == db.list_records(path)[0]
    assert approved.original_notes == ready.original_notes
    history = db.get_audit_history(key, path)
    assert [(h["action"], h["previous_status"], h["new_status"]) for h in history] == [
        ("create", None, "Draft"), ("update", "Draft", "Draft"),
        ("submit", "Draft", "Submitted"), ("review", "Submitted", "Reviewed"),
        ("approve", "Reviewed", "Approved"),
    ]
    assert json.loads(history[1]["change_details"])["fields"] == ["equipment_ids", "reagents"]
    assert history[-1]["actor"] == approver
    assert datetime.fromisoformat(history[-1]["timestamp"]).tzinfo == UTC


def test_human_actions(path, ready):
    key = ready.experiment_id
    db.submit_record(key, "author", path)
    for operation in (db.review_record, db.approve_record):
        for actor in (None, "", "human:", "ai", "ai:gemini", "human:AI"):
            with pytest.raises(ValueError, match="human"):
                operation(key, actor, path)
        operation(key, "human:alex", path)


def test_audit_failure_rolls_back_update(path, draft):
    with sqlite3.connect(path) as conn:
        conn.execute("""CREATE TRIGGER reject_audit BEFORE INSERT ON audit_log
                        BEGIN SELECT RAISE(ABORT, 'audit failure'); END""")
    conn.close()
    with pytest.raises(sqlite3.IntegrityError, match="audit failure"):
        db.update_draft(draft.experiment_id, {"title": "changed"}, "author", path)
    assert db.get_record(draft.experiment_id, path) == draft
