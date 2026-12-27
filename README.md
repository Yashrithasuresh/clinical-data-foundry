# Clinical Data Foundry
A local research workspace for the Dumroo Mini Clinical Data Platform challenge. The dashboard runs without hosted APIs or paid services.

## Run locally
Use Python 3.12. From the repository directory on Windows:

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python pipeline.py --data-dir "../coherent-clinical-data-csv"
.venv/Scripts/python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 for the dashboard or /docs for the API. On Linux/macOS use .venv/bin/python. Keep the four organizer-supplied CSVs outside Git. Source: MITRE Coherent Data Set, CC BY 4.0.

## Demonstrate
Open the dashboard to see the published result, run a drug query for metformin, and expand the source ledger. Use a lab query with a deliberately high threshold to demonstrate suppression. Run the bad-input and recovery demonstrations with:

```powershell
.venv/Scripts/python -m pytest -v
```

The fixture supplies an impossible date, an unknown patient, an unsupported HbA1c unit and an exact duplicate. The tests check each disposition and verify that failed ingestion preserves the previous release. The demo dataset uses synthetic boundary cases and can run independently of the organizer's download.

## Operating rules
The source folder is read-only. Stage raw tables privately, then publish a closed database using an atomic release pointer. Structural CSV errors stop ingestion; optional stop dates can be blank. A stop preceding its start is invalid. Deduplicate complete matching records and preserve distinct prescriptions. Unknown drugs and labs are recorded as rejects. Canonical units are fixed in vocabulary.json; the protein concentration conversion between g/L and g/dL uses a factor of ten. Unsupported units are recorded for review. Admins can inspect source, ordinal, and reason in the local audit table. Only aggregate results reach the dashboard.

The private .runtime directory contains the pseudonymization key, release pointer and database files; keep it on the operator's machine. Preserve the key for stable IDs. Run the API on loopback. See SUBMISSION.md for design limits, disclosure policy, bonuses and AI log.

