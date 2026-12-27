"""Streamlit interface for synthetic documentation demonstrations."""
import csv
import io
import sqlite3
from pathlib import Path

import streamlit as st
from pydantic import ValidationError

import ai_assistant as ai
import database as db
from models import ExperimentRecord, RecordStatus

TITLE = "LabQMS-AI — Intelligent Laboratory Documentation Assistant"
PATH = db.DEFAULT_DB
state = st.session_state
META = ["scientist_name", "project_name", "title", "experiment_date", "sop_reference", "sop_version"]
DETAIL = ["objective", "sample_ids", "equipment_ids", "reagents", "procedure",
          "results_and_observations", "deviations_from_sop", "ai_summary"]
LABEL = {"title": "Experiment title", "sop_reference": "SOP reference", "sop_version": "SOP version",
         "original_notes": "Raw laboratory notes", "sample_ids": "Sample IDs",
         "equipment_ids": "Equipment IDs", "reagents": "Reagents · name | lot number",
         "procedure": "Procedure", "deviations_from_sop": "Human-confirmed SOP deviations",
         "ai_summary": "AI summary"}


def label(field):
    return LABEL.get(field, field.replace("_", " ").capitalize())


def encode(record, field):
    value = getattr(record, field)
    if field == "experiment_date":
        return value
    if field == "reagents":
        return "\n".join(f"{r.name or ''} | {r.lot_number or ''}" for r in value)
    return "\n".join(value) if isinstance(value, list) else value or ""


def inputs(prefix, fields, record=None):
    values = {}
    columns = st.columns(2)
    for i, field in enumerate(fields):
        key = prefix + field
        if record is not None and key not in state:
            state[key] = encode(record, field)
        col = columns[i % 2] if field != "original_notes" else st
        if field == "experiment_date":
            value = col.date_input(label(field), value=None, key=key)
        elif field in META:
            value = col.text_input(label(field), key=key)
        else:
            value = col.text_area(label(field), key=key, height=150 if field == "original_notes" else 100)
        if field in ("procedure", "sample_ids", "equipment_ids", "reagents"):
            value = [line.strip() for line in value.splitlines() if line.strip()]
            if field == "reagents":
                value = [dict(name=row.partition("|")[0].strip() or None,
                              lot_number=row.partition("|")[2].strip() or None) for row in value]
        values[field] = value if value != "" else None
    return values


def readiness(record):
    missing = record.validate_for_submission()
    if missing:
        st.warning("Missing metadata · " + ", ".join(missing))
    else:
        st.success("All required fields are present.")
    return not missing


def reset_new():
    for key in list(state):
        if key.startswith("new_"):
            del state[key]


def analyse(notes, sop, mode, example):
    if not notes.strip():
        raise ValueError("Enter synthetic notes or load the ELISA example.")
    if mode == "Demo mode" and notes == example.original_notes and not sop.strip():
        return example, "Synthetic ELISA fixture · offline", [
            "What lot number and equipment ID are missing from the mock log?"
        ], example.validate_for_submission(), None
    result = ai.suggest_record(notes, sop, demo=mode == "Demo mode")
    record = ExperimentRecord(
        objective=result.objective, sample_ids=result.sample_ids, equipment_ids=result.equipment_ids,
        procedure=result.procedure, reagents=result.reagents, ai_summary=result.summary,
        results_and_observations="\n".join(x for x in [result.results, result.observations] if x),
    )
    return (record, result.source, result.follow_up_questions, result.missing_metadata,
            result.possible_sop_deviations)


def new_experiment():
    example = ExperimentRecord.model_validate_json(
        Path(__file__).with_name("data").joinpath("example_elisa.json").read_text(encoding="utf8")
    )
    left, right = st.columns(2)
    if left.button("Load synthetic ELISA example"):
        reset_new()
        for field in META + ["original_notes"]:
            state["new_" + field] = encode(example, field)
    right.button("Clear form", on_click=reset_new)
    values = inputs("new_", META)
    sop = st.text_area("SOP text (optional)", key="new_sop")
    values.update(inputs("new_", ["original_notes"]))
    notes = values["original_notes"] or ""
    mode = st.radio("Analysis mode", ["Demo mode", "Gemini AI mode"], horizontal=True, key="new_mode")
    if mode == "Demo mode":
        st.caption("Offline · Use the unchanged ELISA example without SOP text, or enter fields manually.")
    else:
        st.warning("Analyse Notes sends the synthetic notes and SOP text to Gemini.")
    source = (notes, sop, mode)
    if state.get("new_source") != source:
        if "new_analysis" in state:
            for field in DETAIL:
                state.pop("new_" + field, None)
        state.pop("new_analysis", None)
        state["new_source"] = source
    if st.button("Analyse Notes", type="primary"):
        state.pop("new_analysis", None)
        try:
            with st.spinner("Preparing suggestions…"):
                result = analyse(notes, sop, mode, example)
            for field in DETAIL:
                if field != "deviations_from_sop":
                    state["new_" + field] = encode(result[0], field)
            state["new_analysis"] = result[1:]
        except (ai.AssistantError, ValueError) as error:
            st.error(str(error) if not isinstance(error, ValidationError) else "Invalid suggestion fields.")
    st.subheader("Structured fields")
    if "new_analysis" in state:
        origin, questions, missing, flags = state.new_analysis
        st.info(f"Suggestions from {origin} · Check and correct before saving.")
        if missing:
            st.text("Missing at analysis · " + ", ".join(missing))
        if questions:
            st.markdown("**Follow-up questions**")
            for question in questions:
                st.text(question)
        st.text("AI-suggested SOP deviations (human confirmation required) · " + ("Not assessed" if flags is None else
                                                "\n".join(flags) or "None flagged"))
    st.caption("One ID, reagent or procedure step per line. Separate reagent and lot with |.")
    st.caption("Enter your own SOP assessment, including an explicit statement if no deviations occurred.")
    values.update(inputs("new_", DETAIL))
    record = ExperimentRecord(**values)
    readiness(record)
    if st.button("Save draft", type="primary"):
        saved = db.create_draft(record, record.scientist_name or "demo-user", PATH)
        state.notice = f"Draft saved · {saved.experiment_id}"
        reset_new()
        st.rerun()


def readable(record):
    return "\n\n".join(f"{label(k)}\n{encode(record, k) or '—'}" for k in
                       ["experiment_id", "status", *META, "original_notes", *DETAIL,
                        "created_at", "updated_at", "missing_metadata_fields"])


def select_record(records, key):
    if not records:
        st.info("No matching experiments. Start in New Experiment.")
        return None
    options = {str(r.experiment_id): r for r in records}
    def description(uid):
        r = options[uid]
        return f"{r.title or 'Untitled'} · {r.status} · {uid[:8]}"
    uid = st.selectbox("Experiment", list(options), format_func=description, key=key)
    record = options[uid]
    with st.expander("Record details", expanded=True):
        st.text(readable(record))
    return record


def records_page(records):
    status = st.selectbox("Filter by status", ["All", *[s.value for s in RecordStatus]])
    matches = [r for r in records if status == "All" or r.status == status]
    record = select_record(matches, "browse")
    if not record:
        return
    uid = str(record.experiment_id)
    a, b = st.columns(2)
    a.download_button("Download JSON", record.model_dump_json(indent=2), uid + ".json", "application/json")
    b.download_button("Download text", readable(record), uid + ".txt", "text/plain")
    if record.status == RecordStatus.DRAFT:
        with st.expander("Edit draft"):
            fields = META + DETAIL
            if record.original_notes is None:
                fields += ["original_notes"]
            else:
                st.caption("Original notes are locked.")
            st.caption("One ID, reagent or step per line. Separate reagent and lot with |.")
            values = inputs(uid, fields, record)
            actor = st.text_input("Editor name", key=uid + "editor")
            if st.button("Save changes", disabled=not actor.strip()):
                db.update_draft(uid, values, actor, PATH)
                state.notice = "Draft updated."
                st.rerun()


def workflow(records):
    record = select_record(records, "workflow")
    if not record:
        return
    ready = readiness(record)
    actions = {"Draft": ("Submit", db.submit_record), "Submitted": ("Review", db.review_record),
               "Reviewed": ("Approve", db.approve_record)}
    if record.status not in actions:
        st.info("Approved · This record is locked.")
        return
    name, action = actions[record.status]
    st.caption("Simulated human identities only. No authentication or electronic signatures.")
    actor = st.text_input("Actor name", key=f"{record.experiment_id}-{name}")
    if st.button(name, type="primary", disabled=not actor.strip() or not ready):
        identity = "human:" + ".".join(actor.split())
        action(record.experiment_id, identity, PATH)
        state.notice = f"{name} action recorded."
        st.rerun()


def audit(records):
    rows = [entry for r in records for entry in db.get_audit_history(r.experiment_id, PATH)]
    if not rows:
        st.info("No audit events yet.")
        return
    rows.sort(key=lambda row: row["audit_id"], reverse=True)
    st.caption("All timestamps in UTC · Most recent first")
    st.dataframe(rows, hide_index=True)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        # Treat user-supplied actor names as text when opened in a spreadsheet.
        actor = row["actor"]
        if actor.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
            row = {**row, "actor": "'" + actor}
        writer.writerow(row)
    st.download_button("Download CSV", output.getvalue(), "audit.csv", "text/csv")


def main():
    st.set_page_config(page_title=TITLE, layout="wide")
    # Retain the new experiment form even while its widgets are off screen.
    for key in list(state):
        if key.startswith("new_"):
            state[key] = state[key]
    st.sidebar.title("LabQMS-AI")
    page = st.sidebar.radio("Workspace", ["Dashboard", "New Experiment", "Experiment Records",
                                         "Review and Approval", "Audit Trail"])
    st.title(TITLE)
    st.caption("Proof of concept · Synthetic data only · No ISO 9001 certification")
    st.header(page)
    if "notice" in state:
        st.success(state.pop("notice"))
    db.init_db(PATH)
    if page == "New Experiment":
        new_experiment()
        return
    records = db.list_records(PATH)
    if page == "Dashboard":
        cols = st.columns(5)
        cols[0].metric("Total records", len(records), border=True)
        for col, status in zip(cols[1:], RecordStatus):
            col.metric(status.value, sum(r.status == status for r in records), border=True)
        st.info("Open New Experiment and load the synthetic ELISA example to try the workflow.")
    elif page == "Experiment Records":
        records_page(records)
    elif page == "Review and Approval":
        workflow(records)
    else:
        audit(records)


try:
    main()
except (sqlite3.Error, OSError, KeyError):
    st.error("Could not access local records or example data. Check the data directory and refresh.")
except ValidationError:
    st.error("Invalid record fields. Check the entered values.")
except ValueError as error:
    st.error(str(error))
