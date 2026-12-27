# LabQMS-AI security and limitations

[README](../README.md) · [Validation report](VALIDATION_REPORT.md)

**Use synthetic data only.** This local prototype has no ISO 9001 certification or compliance validation. Do not use it as an authoritative laboratory record system or for regulated decisions.

## Open dependency finding

| Item | Prior scan result |
| --- | --- |
| Package | Pillow 13.0.0 |
| Advisory | [GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) |
| Impact | Certain integer division or modulo operations in Pillow ImageMath can crash the process. |
| Patched version | None reported by the scan |
| Exposure | The reviewed application code did not invoke the affected ImageMath operations. |

Keep the finding open until reassessed. Check the advisory for updates, test a patched release when available and repeat the dependency scan. The earlier scan is a point-in-time result.

## Repository audit

- The pre-publication review scanned 13 project files and found no apparent hardcoded credentials or private data. The private environment file and local database were outside the scan.
- The workspace had no Git repository at audit time. Tracked files and commit history could not be checked. Review the staging area and any available history before publication.
- A disposable repository verified 26 exclusion cases covering local environment files, common credentials, Streamlit secrets, SQLite databases and sidecars, caches and virtual environments. Ignore rules cannot protect secrets placed in ordinary source files or remove previously tracked content.
- The configuration template contains a blank API key and an example model identifier. Keep local credentials private. Inspect screenshots, exported files and logs before sharing.

## Application boundaries

| Area | Implemented controls | Remaining limitation |
| --- | --- | --- |
| Identity | Review and approval require a declared human actor identifier. | Anyone can enter a simulated name. There is no identity verification, separation of duties or authenticated electronic signature. |
| Workflow | The database interface checks status transitions, locks submitted records against draft edits and preserves supplied source notes. | Direct access to the SQLite file bypasses application controls. Restrict local file access. |
| Audit trail | Parameterised SQL and a shared transaction keep each record write and audit event together. | The log is not tamper-evident. Changed field names cannot reconstruct every prior value. |
| Metadata | Submission checks require populated documentation fields. | A complete field can still be inaccurate. A human must check the source and confirm deviations. |
| AI | Structured responses undergo Pydantic validation. The assistant has no database write or approval interface. | Schema validation cannot guarantee factual accuracy or prevent every prompt injection. Treat suggestions as unverified. |
| Exports | The CSV exporter prefixes potentially formula-like actor names with an apostrophe. | Treat downloads as local copies of their contents. Review them before opening in spreadsheet software or sharing. |

## Data handling

The offline ELISA example uses local synthetic data. Live analysis sends the entered notes and optional SOP text to Google Gemini. Do not enter real laboratory, personal, proprietary or credential data. The completed tests used mocks and did not validate the live service.

SQLite retains drafts and their audit events across sessions. The application does not provide a managed backup, retention or recovery process. Keep the demonstration local and limit access to its files.
