"""Local SQLite storage. Call init_db before use.

Review and approval require human:<id>. The caller declares identity and must
keep these actions under human control. This prototype does not authenticate.
"""

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from models import ExperimentRecord, RecordStatus, utc_now

DEFAULT_DB = Path(__file__).resolve().parent / "data" / "labqms.db"


@contextmanager
def _connection(path, *, write=False):
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        if write:
            # Serialize writers before checking the current status.
            db.execute("BEGIN IMMEDIATE")
        yield db


def init_db(db_path=DEFAULT_DB):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with _connection(db_path, write=True) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS experiment_records (
                experiment_id TEXT PRIMARY KEY NOT NULL,
                record_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Draft','Submitted','Reviewed','Approved')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                audit_id INTEGER PRIMARY KEY,
                experiment_id TEXT NOT NULL REFERENCES experiment_records(experiment_id),
                action TEXT NOT NULL,
                actor TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                previous_status TEXT,
                new_status TEXT NOT NULL,
                change_details TEXT NOT NULL
            )
        """)


def _decode(row):
    return ExperimentRecord.model_validate_json(
        row["record_json"], context={"human_approved": row["status"] == RecordStatus.APPROVED}
    )


def _get(db, experiment_id):
    row = db.execute(
        "SELECT * FROM experiment_records WHERE experiment_id = ?", (str(experiment_id),)
    ).fetchone()
    return _decode(row) if row else None


def get_record(experiment_id, db_path=DEFAULT_DB):
    with _connection(db_path) as db:
        return _get(db, experiment_id)


def list_records(db_path=DEFAULT_DB):
    with _connection(db_path) as db:
        return [_decode(row) for row in db.execute(
            "SELECT * FROM experiment_records ORDER BY created_at DESC, experiment_id"
        )]


def get_audit_history(experiment_id, db_path=DEFAULT_DB):
    with _connection(db_path) as db:
        rows = db.execute(
            "SELECT * FROM audit_log WHERE experiment_id = ? ORDER BY audit_id",
            (str(experiment_id),),
        )
        return [dict(row) for row in rows]


def _save(db, record, actor, action, previous=None, fields=()):
    if not isinstance(actor, str) or not actor.strip():
        raise ValueError("Actor is required")
    key = str(record.experiment_id)
    payload = record.model_dump_json(exclude={"missing_metadata_fields"})
    timestamp = record.updated_at.isoformat()
    if previous is None:
        db.execute(
            """INSERT INTO experiment_records
               (experiment_id, record_json, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?)""",
            (key, payload, record.status, record.created_at.isoformat(), timestamp),
        )
    else:
        db.execute(
            """UPDATE experiment_records SET record_json=?, status=?, updated_at=?
               WHERE experiment_id=?""",
            (payload, record.status, timestamp, key),
        )
    db.execute(
        """INSERT INTO audit_log
           (experiment_id, action, actor, timestamp, previous_status, new_status, change_details)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (key, action, actor.strip(), timestamp, previous, record.status,
         json.dumps({"fields": sorted(fields)})),
    )
    return record


def create_draft(record: ExperimentRecord, actor: str, db_path=DEFAULT_DB):
    draft = ExperimentRecord.model_validate(record.model_dump(exclude={"missing_metadata_fields"}))
    if draft.status != RecordStatus.DRAFT:
        raise ValueError("Only drafts can be created")
    draft.updated_at = utc_now()
    with _connection(db_path, write=True) as db:
        return _save(db, draft, actor, "create")


def _require(db, experiment_id, expected):
    record = _get(db, experiment_id)
    if record is None:
        raise KeyError(str(experiment_id))
    if record.status != expected:
        raise ValueError(f"Expected {expected}, found {record.status}")
    return record


def update_draft(experiment_id, changes: dict, actor: str, db_path=DEFAULT_DB):
    """Accept source notes once if the draft was created without them."""
    with _connection(db_path, write=True) as db:
        record = _require(db, experiment_id, RecordStatus.DRAFT)
        editable = set(ExperimentRecord.model_fields) - {
            "experiment_id", "status", "created_at", "updated_at"
        }
        if record.original_notes is not None:
            editable.remove("original_notes")
        if not changes or changes.keys() - editable:
            raise ValueError("Expected editable draft fields only")
        data = record.model_dump(exclude={"missing_metadata_fields"})
        updated = ExperimentRecord.model_validate({**data, **changes, "updated_at": utc_now()})
        return _save(db, updated, actor, "update", record.status, changes)


def _transition(experiment_id, actor, db_path, action):
    expected, target = {
        "submit": (RecordStatus.DRAFT, RecordStatus.SUBMITTED),
        "review": (RecordStatus.SUBMITTED, RecordStatus.REVIEWED),
        "approve": (RecordStatus.REVIEWED, RecordStatus.APPROVED),
    }[action]
    if action in ("review", "approve"):
        if not isinstance(actor, str) or not re.fullmatch(r"human:[\w.@+-]+", actor):
            raise ValueError("Expected human:<id>")
        if actor.split(":")[1].lower() in {"ai", "gemini", "assistant", "bot", "system"}:
            raise ValueError("Expected human:<id>")
    with _connection(db_path, write=True) as db:
        record = _require(db, experiment_id, expected)
        if action == "submit" and (missing := record.validate_for_submission()):
            raise ValueError("Missing metadata: " + ", ".join(missing))
        data = record.model_dump(exclude={"missing_metadata_fields"})
        data.update(status=target, updated_at=utc_now())
        updated = ExperimentRecord.model_validate(data, context={"human_approved": action == "approve"})
        return _save(db, updated, actor, action, expected, ["status"])


def submit_record(experiment_id, actor, db_path=DEFAULT_DB):
    return _transition(experiment_id, actor, db_path, "submit")


def review_record(experiment_id, actor, db_path=DEFAULT_DB):
    return _transition(experiment_id, actor, db_path, "review")


def approve_record(experiment_id, actor, db_path=DEFAULT_DB):
    return _transition(experiment_id, actor, db_path, "approve")
