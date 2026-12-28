# Clinical Data Foundry

A research dashboard for the Dumroo Mini Clinical Data Platform challenge. It turns four synthetic clinical CSVs into a DuckDB database that researchers can query for patient counts. The pipeline records why it rejects a row, and the dashboard lets reviewers inspect the cleaning totals for each source.

**66 patients** in the supplied dataset met the study criteria. Each had a diabetes diagnosis (SNOMED `44054006`) at any time, was at least 18 on the earliest metformin start date, and had an HbA1c result (LOINC `4548-4`) **above 5.7% on a later calendar day**. The pipeline computes the result for each input folder.

**[Explore the live dashboard](https://clinical-data-foundry.onrender.com)** ? [API playground](https://clinical-data-foundry.onrender.com/docs) ? [Design and AI log](SUBMISSION.md)

On the dashboard, change the study threshold from **5.7%** to **6%**. The count changes from **66** to **36** patients while the age, diagnosis, and medication rules stay the same. You can reproduce both results directly through the API: [HbA1c above 5.7%](https://clinical-data-foundry.onrender.com/api/research) ? [HbA1c above 6%](https://clinical-data-foundry.onrender.com/api/research?above=6).

The hosted API calculates counts from aggregate groups derived from the full organizer dataset. Each published lab or study group contains at least ten distinct patients. The threshold menu lists the cutoffs those groups support. The **Bad-input checks** panel uses a separate synthetic fixture to demonstrate how the pipeline handles faulty records.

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

## Deploy the private totals on Render

1. Run the local pipeline against the organizer?s four CSVs. From the repository directory, run `.\.venv\Scripts\python export_release.py` on Windows or `.venv/bin/python export_release.py` on Linux/macOS. This generates the Git-ignored `aggregate_release.json` and verifies the default study count against the local patient-level query.
2. Connect the repository to a Render Python web service. Set the build command to `pip install -r requirements.txt` and the start command to `uvicorn app:app --host 0.0.0.0 --port $PORT`.
3. Under **Environment ? Secret Files**, add `aggregate_release.json` and paste the generated file contents. Save and deploy. The service reads the file at `/etc/secrets/aggregate_release.json`. Keep the source CSVs, DuckDB release, and pseudonymization key on the machine that runs ingestion.
4. Verify the release using the two study links above. For the supplied input they return 66 and 36 respectively. An earlier 12-patient demo returned 10 for the default study question.

## How a release works

The Python CLI validates dates, checks patient references, resolves generic drug names, and applies lab-specific unit rules. Each removed record gets a source ordinal and a reason. For each file, accepted rows plus removals must equal the input row count.

Direct identifiers are excluded from the research tables. A keyed pseudonym links each patient's records. The pipeline shifts that patient's dates by a consistent offset and verifies that the study cohort membership is preserved. Only after verification does it switch the active database release. A failed run leaves the previous release available.

Locally, FastAPI queries the active DuckDB release read-only. On Render, the research endpoints use the private aggregate file.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/research` | Return the study cohort count, subject to suppression. |
| `POST /api/count` | Count patients by diagnosis code, generic ingredient, or lab code and threshold. Example body: `{"field":"lab","term":"4548-4","above":5.7}`. |
| `GET /api/release` | Return the release identifier, input fingerprints, and aggregate cleaning report. |
| `GET /api/options` | List available hosted filters and supported study and lab thresholds. |
| `GET /api/validation` | Show the hosted validation fixture?s rejection reasons and counts. |

## Verify the pipeline

Run `.\.venv\Scripts\python -m pytest -v` on Windows or `.venv/bin/python -m pytest -v` on Linux/macOS. The tests create a small synthetic dataset and run independently of the organizer's download. They exercise an impossible date, an unknown patient, an incompatible unit, an exact duplicate, same-day and threshold boundaries, suppression, and recovery after a failed release.

## Data and scope

Built for local use with synthetic records from the [MITRE Coherent Data Set](https://registry.opendata.aws/synthea-coherent-data/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep the source CSVs and the generated `.runtime/` directory private. That directory holds the database and the key needed to reproduce stable patient IDs.

The vocabulary covers the supplied extract. Unknown drugs, unknown labs, and unsupported units require review. Small-count suppression alone cannot prevent disclosure through comparisons between overlapping queries. The [submission notes](SUBMISSION.md) describe this limit and the proposed controls for shared use.
