from datetime import UTC
from pathlib import Path

import pytest
from pydantic import ValidationError

from models import ExperimentRecord, RecordStatus


@pytest.fixture
def example():
    path = Path(__file__).resolve().parents[1] / "data" / "example_elisa.json"
    return ExperimentRecord.model_validate_json(path.read_text(encoding="utf-8"))


def test_valid_record(example):
    example.reagents[0].lot_number = "SIM-LOT-1"
    example.equipment_ids = ["SIM-READER-1"]
    assert example.validate_for_submission() == []
    assert example.missing_metadata_fields == []


def test_incomplete_draft():
    draft = ExperimentRecord(title="  ")
    assert {"title", "experiment_date", "reagents", "original_notes"} <= set(
        draft.validate_for_submission()
    )
    assert draft.original_notes is None
    assert draft.experiment_id != ExperimentRecord().experiment_id
    assert draft.created_at.tzinfo == draft.updated_at.tzinfo == UTC


def test_default_status():
    assert ExperimentRecord().status == RecordStatus.DRAFT


def test_missing_metadata(example):
    assert set(example.missing_metadata_fields) == {"equipment_ids", "reagents[0].lot_number"}
    assert example.reagents[0].lot_number is None
    assert example.equipment_ids == []


def test_preserve_notes():
    notes = "  Original\r\nnotes  "
    record = ExperimentRecord(original_notes=notes)
    record.ai_summary = "Summary"
    with pytest.raises(ValidationError):
        record.original_notes = "Replacement"
    assert record.original_notes == notes


def test_approval_requires_trusted_context():
    with pytest.raises(ValidationError, match="human approval"):
        ExperimentRecord.model_validate({"status": "Approved", "human_approved": True})
    draft = ExperimentRecord()
    with pytest.raises(ValidationError, match="human approval"):
        draft.status = RecordStatus.APPROVED
    assert draft.status == RecordStatus.DRAFT
