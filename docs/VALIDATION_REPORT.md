# LabQMS-AI validation report

[README](../README.md) · [Security and limitations](SECURITY_LIMITATIONS.md)

## Outcome

The clean installation succeeded. All 28 automated tests passed on the second run. The dependency audit found one known vulnerability. These results describe the completed prototype checks and do not establish production readiness or regulatory compliance.

## Clean environment

| Check | Recorded result |
| --- | --- |
| Environment | Temporary micromamba environment `labqms-validation` with Python 3.11.18 and pip |
| Installation | All direct dependencies installed from [requirements.txt](../requirements.txt) |
| Dependency consistency | `pip check` reported no broken requirements |
| Test isolation | Source, tests and synthetic fixture copied to a temporary directory. Database tests and AppTest used temporary SQLite paths. |
| External services | Gemini requests mocked. No live model or credential validation. |

The direct pins were Streamlit 1.69.0, Pydantic 2.14.4, google-genai 3.12.0, python-dotenv 1.2.5 and pytest 9.2.0. Transitive versions can change on a later installation.

## Automated tests

The first run completed in 11.05 seconds with 27 passes and one failure. The demo workflow exceeded Streamlit AppTest's three-second timeout while navigating to **Audit Trail**. The full rerun passed in **1.33 seconds** without source changes. The cause of the timeout was not established.

| Suite | Passed on rerun | Coverage |
| --- | ---: | --- |
| [Models](../tests/test_models.py) | 6 | Draft defaults, missing fields, source notes and approval validation |
| [Database](../tests/test_database.py) | 6 | Persistence, transitions, audit events and rollback |
| [Assistant](../tests/test_ai_assistant.py) | 12 | Structured output, missing configuration, error paths and offline mode |
| [Streamlit](../tests/test_app.py) | 4 | Navigation, ELISA workflow, Gemini failure and separate human confirmation |
| **Total** | **28** | |

## Dependency audit

The validation run captured installed versions before adding pip-audit 2.10.1. The initial scanner rejected a local URL for the conda-installed `packaging` distribution. The scan input used its installed version, `packaging==26.4`, instead. No application dependency was upgraded.

The strict scan covered all **56 entries** in the snapshot and reported **one vulnerability in Pillow 13.0.0**, [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). No fixed version was listed in that result. The passing consistency check and the vulnerability finding measure different properties.

## Repeat the checks

Use a fresh environment name and a clean working copy containing only the project source, tests, requirements and synthetic fixture. Run the following from that copy.

```bash
micromamba create -n labqms-validation -c conda-forge python=3.11 pip -y
micromamba run -n labqms-validation python -m pip install -r requirements.txt
micromamba run -n labqms-validation python -m pip check
micromamba run -n labqms-validation python -m pytest tests/ -v
```

For a new scan, capture the dependency versions before installing the scanner. The following uses a temporary file and version pins to avoid local package URLs.

```bash
snapshot=$(mktemp)
micromamba run -n labqms-validation python -m pip list --format=freeze --exclude pip --exclude setuptools --exclude wheel > "$snapshot"
micromamba run -n labqms-validation python -m pip install pip-audit
micromamba run -n labqms-validation python -m pip_audit -r "$snapshot" --no-deps --disable-pip --strict
```

Package resolution and advisory data may change. Recheck the package count and findings on each run.
