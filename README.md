# LabQMS-AI — Intelligent Laboratory Documentation Assistant

LabQMS-AI is a one-day proof of concept for a vaccine research laboratory. It helps scientists turn free-text notes into structured experiment records, identify missing information and document human review decisions.

**Synthetic data only.** The offline demonstration needs no API key. This prototype has no ISO 9001 certification and has not undergone compliance validation.

[Validation report](docs/VALIDATION_REPORT.md) · [Security and limitations](docs/SECURITY_LIMITATIONS.md)

## The documentation problem

A laboratory note can describe a result clearly while omitting the reagent lot, equipment identifier or applicable standard operating procedure (SOP). Those omissions make it harder for a reviewer to trace how a record was produced.

LabQMS-AI explores three objectives. Preserve the original notes, surface gaps before submission and keep decisions about deviations and approval with people.

## What you can do

| Workspace | Laboratory documentation task |
| --- | --- |
| Dashboard | See total records and the number waiting at each workflow stage. |
| New Experiment | Capture project and SOP details, inspect suggested fields and follow-up questions, and correct the draft. |
| Experiment Records | Filter by status, inspect source notes, edit drafts and export individual records as JSON or readable text. |
| Review and Approval | Check required metadata and record each human decision in sequence. |
| Audit Trail | Trace record changes by time and actor and download the event history as CSV. |

## Demonstration Screenshots

Follow a synthetic experiment from entry to review. Select a screenshot to open the full-size image.

| Step | Screenshot | What to look for |
| --- | --- | --- |
| 01 | [Dashboard](docs/screenshots/01_dashboard.png) | Check the number of records at each workflow stage. |
| 02 | [Experiment input](docs/screenshots/02_experiment_input.png) | Capture the experiment details and original laboratory notes. |
| 03 | [Gemini AI analysis](docs/screenshots/03_gemini_ai_analysis.png) | Compare suggested fields with the source notes before saving. |
| 04 | [Metadata validation](docs/screenshots/04_metadata_validation.png) | Identify missing information that blocks submission. |
| 05 | [Review and approval](docs/screenshots/05_review_approval.png) | Inspect the record and the workflow action available to a simulated actor. |
| 06 | [Audit trail](docs/screenshots/06_audit_trail.png) | Trace the sequence of changes by timestamp, actor and status. |

## Quick start

From the project root, with micromamba installed, run the following commands.

```bash
micromamba create -n labqms-ai -c conda-forge python=3.11 pip -y
micromamba run -n labqms-ai python -m pip install -r requirements.txt
micromamba run -n labqms-ai python -m pip check
micromamba run -n labqms-ai python -m streamlit run app.py
```

Open the local URL printed by Streamlit. The application initializes `data/labqms.db` on startup. Saved demo records persist across sessions.

## Try the offline ELISA demonstration

1. Open **New Experiment** and select **Load synthetic ELISA example**. Leave the supplied notes unchanged and the optional SOP text blank.
2. Keep **Demo mode** selected and click **Analyse Notes**. The app displays predefined fields from [the synthetic example](data/example_elisa.json) without calling Gemini.
3. Compare the source notes with the results. At 450 nm, the simulated absorbance is **0.82 for SIM-001** and **0.34 for SIM-002**. The example deliberately omits the reagent lot number and equipment ID.
4. Select **Save draft** with those gaps still present. Open **Review and Approval** to see why submission is blocked. The human-confirmed SOP field also requires a statement.
5. In **Experiment Records**, select the draft and open **Edit draft**. For this demonstration, use the fictional entry `Simulated ELISA detection reagent | DEMO-LOT-01` and equipment ID `DEMO-READER-01`. Read the original notes and enter your own assessment under **Human-confirmed SOP deviations**. Enter a simulated editor name and select **Save changes**.
6. Return to **Review and Approval**. Enter a simulated actor name for each action and proceed through **Submit**, **Review** and **Approve**. Inspect the resulting events in **Audit Trail**.

The offline example demonstrates the interface and validation rules. It does not perform AI inference or analyse arbitrary notes.

## Optional live Gemini mode

Copy the template only if you do not already have a local configuration.

```bash
cp -n .env.example .env
```

The template contains an empty key and an example model identifier.

```dotenv
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
```

Set the key privately in your local `.env` or process environment. Keep credentials out of source files, notes, screenshots and exports. Restart Streamlit after changing the configuration.

In **New Experiment**, enter synthetic notes and optionally supply synthetic SOP text. Choose **Gemini AI mode** and click **Analyse Notes**. This sends the notes and supplied SOP text to Google Gemini. Review the extracted fields, missing metadata and follow-up questions before saving. A failed request displays an error without switching to demo output.

Possible SOP deviations are suggestions requiring human confirmation. Without relevant SOP text, the assistant should leave them unassessed. The editable human assessment stays separate from AI suggestions.

## Record lifecycle and traceability

**Draft → Submitted → Reviewed → Approved**

| Status | Permitted next step |
| --- | --- |
| Draft | Save incomplete work or edit fields. Submit only after required fields are present. |
| Submitted | A simulated human actor records review. |
| Reviewed | A simulated human actor records approval. |
| Approved | View or export the locked record. |

Validation checks experiment details, SOP reference and version, sample and equipment IDs, reagent names and lots, objective, source notes, procedure, results and observations, and a deviation statement. An AI summary is optional. Presence checks cannot establish scientific accuracy.

Once supplied, original notes cannot be overwritten through the draft editor. Each successful write and its audit event share one SQLite transaction. Events include the UTC timestamp, experiment ID, actor, action, previous and new status, and change details. The log identifies edited fields without storing a full before-and-after snapshot.

## Architecture

```mermaid
flowchart TD
    User["Scientist or reviewer"] --> UI["app.py · Streamlit"]
    Fixture["data/example_elisa.json"] -->|Offline example| UI
    UI -->|Live analysis| Assistant["ai_assistant.py · Pydantic suggestion schema"]
    Assistant -->|Notes and optional SOP text| Gemini["Google Gemini"]
    Gemini -->|Structured JSON| Assistant
    Assistant -->|Validated suggestions| UI
    UI -->|Draft fields| Model["models.py · ExperimentRecord"]
    UI -->|Save, retrieve and transition| DB["database.py · sqlite3"]
    DB -->|Validate records and submission readiness| Model
    DB <-->|Records and audit events| SQLite[("data/labqms.db")]
```

Python 3.11 runs the Streamlit interface. Pydantic v2 validates records and AI responses. The Google GenAI SDK handles optional Gemini requests, and python-dotenv loads local configuration. SQLite uses Python's built-in driver. pytest and Streamlit AppTest cover the models, storage, assistant and interface.

## Validation

```bash
micromamba run -n labqms-ai python -m pytest tests/ -v
```

The clean installation succeeded on Python 3.11.18 and `pip check` found no conflicts. The first run hit a Streamlit AppTest timeout. **All 28 tests passed on rerun in 1.33 seconds.** Gemini calls were mocked. See the [validation report](docs/VALIDATION_REPORT.md) for the test breakdown and scan scope.

## Security and limitations

- The dependency scan flagged **Pillow 13.0.0** under [CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The scan reported no patched version. The finding remains open in this report.
- Actor names simulate identities. The prototype provides no authentication, verified electronic signatures or tamper-proof storage.
- Use only synthetic data. Live Gemini operation was not verified. No certification or regulatory compliance claim is made.

See [Security and limitations](docs/SECURITY_LIMITATIONS.md) before sharing or extending the prototype.

## Future development

- Add authenticated roles and enforce independent review and approval.
- Retain versioned changes and provide a comparison view for reviewers.
- Add a dependency lock file, scheduled vulnerability checks and clean-install tests in continuous integration.
- Evaluate extraction accuracy against a labelled synthetic dataset.

## Author

Dr Bharti Mittal
