"""Documentation records for the synthetic LabQMS-AI prototype."""

from datetime import UTC, date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, ValidationInfo,
    computed_field, field_validator,
)


class RecordStatus(StrEnum):
    DRAFT = "Draft"
    SUBMITTED = "Submitted"
    REVIEWED = "Reviewed"
    APPROVED = "Approved"


class Reagent(BaseModel):
    name: str | None = None
    lot_number: str | None = None


def utc_now() -> datetime:
    return datetime.now(UTC)


def blank(value: str | None) -> bool:
    return not value or not value.strip()


class ExperimentRecord(BaseModel):
    """Drafts may be incomplete. Keep source notes separate from generated text."""

    model_config = ConfigDict(validate_assignment=True)

    experiment_id: UUID = Field(default_factory=uuid4, frozen=True)
    title: str | None = None
    scientist_name: str | None = None
    experiment_date: date | None = None
    project_name: str | None = None
    sop_reference: str | None = None
    sop_version: str | None = None
    sample_ids: list[str] = Field(default_factory=list)
    reagents: list[Reagent] = Field(default_factory=list)
    equipment_ids: list[str] = Field(default_factory=list)
    objective: str | None = None
    original_notes: str | None = Field(default=None, frozen=True)
    procedure: list[str] = Field(default_factory=list, description="Ordered steps")
    results_and_observations: str | None = None
    deviations_from_sop: str | None = None
    ai_summary: str | None = None
    status: RecordStatus = RecordStatus.DRAFT
    created_at: AwareDatetime = Field(default_factory=utc_now, frozen=True)
    updated_at: AwareDatetime = Field(default_factory=utc_now)

    @field_validator("created_at", "updated_at")
    @classmethod
    def normalize_utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @field_validator("status")
    @classmethod
    def require_human_approval(cls, value: RecordStatus, info: ValidationInfo) -> RecordStatus:
        """Only a trusted caller may supply human approval via validation context."""
        if value == RecordStatus.APPROVED and (info.context or {}).get("human_approved") is not True:
            raise ValueError("Approved status requires human approval")
        return value

    def validate_for_submission(self) -> list[str]:
        """Return missing field paths. An explicit deviation statement is required."""
        required = (
            "title", "scientist_name", "project_name", "sop_reference", "sop_version",
            "objective", "original_notes", "results_and_observations", "deviations_from_sop",
        )
        missing = [key for key in required if blank(getattr(self, key))]
        if self.experiment_date is None:
            missing.append("experiment_date")
        for key in ("sample_ids", "equipment_ids", "procedure"):
            items = getattr(self, key)
            if not items or any(blank(item) for item in items):
                missing.append(key)
        if not self.reagents:
            missing.append("reagents")
        for index, reagent in enumerate(self.reagents):
            for key in ("name", "lot_number"):
                if blank(getattr(reagent, key)):
                    missing.append(f"reagents[{index}].{key}")
        return missing

    @computed_field
    @property
    def missing_metadata_fields(self) -> list[str]:
        """Recalculate after edits so missing fields never become stale."""
        return self.validate_for_submission()
