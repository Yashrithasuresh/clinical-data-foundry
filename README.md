# Clinical Data Foundry

A local research dashboard for the Dumroo Mini Clinical Data Platform challenge. It turns four synthetic clinical CSVs into a DuckDB database that researchers can query for patient counts. The pipeline records why it rejects a row, and the dashboard lets reviewers inspect the cleaning totals for each source.

**66 patients** in the supplied dataset met the study criteria. Each had a diabetes diagnosis (SNOMED `44054006`) at any time, was at least 18 on the earliest metformin start date, and had an HbA1c result (LOINC `4548-4`) **above 5.7% on a later calendar day**. The pipeline computes the result for each input folder.

[Open the live dashboard](https://clinical-data-foundry.onrender.com) to explore the official dataset. The public API queries aggregate bands generated from the full private release. Select a supported HbA1c threshold to recalculate the study count. Every published band contains at least ten distinct patients. Patient-level files stay local. Bad-input checks run on a separate synthetic fixture. Regenerate the aggregate index with `python export_release.py` after a full local build.

[Watch the short demo](demo.gif) · [Read the design, limitations, and AI log](SUBMISSION.md)

![Dashboard walkthrough showing the research result, a drug query, count suppression, and bad-input handling](demo.gif)

## Run locally

Use Python 3.12. Clone the repository and open its directory:

```sh
git clone https://github.com/Yashrithasuresh/clinical-data-foundry.git
cd clinical-data-foundry
```

Place the organizer-supplied `patients.csv`, `conditions.csv`, `medications.csv`, and `observations.csv` together in a local folder. The commands below assume that folder is named `coherent-clinical-data-csv` and sits beside the repository. Adjust `--data-dir` to use another compatible folder.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python pipeline.py --data-dir "../coherent-clinical-data-csv"
.\.venv\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

**Linux or macOS**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python pipeline.py --data-dir "../coherent-clinical-data-csv"
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open the [local dashboard](http://127.0.0.1:8000) or try requests in the [interactive API docs](http://127.0.0.1:8000/docs).

## What to try

| Action | What to look for |
| --- | --- |
| Open the dashboard | The study result counts each qualifying patient once. |
| Select **Drug**, enter `metformin`, and run the count | The supplied data returns 215 distinct recipients. The research preset applies additional age, diagnosis, and follow-up criteria. |
| Select **Drug** and enter an ingredient absent from the release | The dashboard withholds the result. All patient counts below 10, including zero, receive the same suppression response. |
| Expand **Review cleaning decisions** | Inspect accepted rows by source and reasons for removal, including 1,249 exact duplicate observations in the supplied data. |

## How a release works

The Python CLI validates dates, checks patient references, resolves generic drug names, and applies lab-specific unit rules. Each removed record gets a source ordinal and a reason. For each file, accepted rows plus removals must equal the input row count.

Direct identifiers are excluded from the research tables. A keyed pseudonym links each patient's records. The pipeline shifts that patient's dates by a consistent offset and verifies that the study cohort membership is preserved. Only after verification does it switch the active database release. A failed run leaves the previous release available.

FastAPI opens the active DuckDB release read-only. The dashboard uses three endpoints:

| Endpoint | Purpose |
| --- | --- |
| `GET /api/research` | Return the study cohort count, subject to suppression. |
| `POST /api/count` | Count patients by diagnosis code, generic ingredient, or lab code and threshold. Example body: `{"field":"lab","term":"4548-4","above":5.7}`. |
| `GET /api/release` | Return the release identifier, input fingerprints, and aggregate cleaning report. |

## Verify the pipeline

Run `.\.venv\Scripts\python -m pytest -v` on Windows or `.venv/bin/python -m pytest -v` on Linux/macOS. The tests create a small synthetic dataset and run independently of the organizer's download. They exercise an impossible date, an unknown patient, an incompatible unit, an exact duplicate, same-day and threshold boundaries, suppression, and recovery after a failed release.

## Data and scope

Built for local use with synthetic records from the [MITRE Coherent Data Set](https://registry.opendata.aws/synthea-coherent-data/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep the source CSVs and the generated `.runtime/` directory private. That directory holds the database and the key needed to reproduce stable patient IDs.

The vocabulary covers the supplied extract. Unknown drugs, unknown labs, and unsupported units require review. Small-count suppression alone cannot prevent disclosure through comparisons between overlapping queries. The [submission notes](SUBMISSION.md) describe this limit and the proposed controls for shared use.
