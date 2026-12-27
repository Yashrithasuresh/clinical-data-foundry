import json
from contextlib import contextmanager
from typing import Literal
import duckdb
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from pipeline import STATE, ROOT, COHORT

app = FastAPI(title="Clinical Data Foundry")


@contextmanager
def database():
    try:
        version = (STATE / "active").read_text().strip()
        with duckdb.connect(str(STATE / (version + ".duckdb")), read_only=True) as db:
            yield db
    except (OSError, duckdb.Error):
        raise HTTPException(503, "Dataset unavailable. Check the ingestion run.") from None


def result(count):
    return {"status": "suppressed"} if count < 10 else {"status": "released", "count": count}


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "index.html")


@app.get("/api/release")
def release():
    with database() as db:
        version, report = db.execute("select * from manifest").fetchone()
        return {"version": version, "sources": json.loads(report)}


@app.get("/api/research")
def research():
    with database() as db:
        return result(db.execute("select count(*) from (" + COHORT + ")").fetchone()[0])


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)
    field: Literal["diagnosis", "drug", "lab"]
    term: str = Field(min_length=1, max_length=100)
    above: float | None = None


@app.post("/api/count")
def count(query: Query):
    if (query.field == "lab") != (query.above is not None):
        raise HTTPException(422, "A numerical threshold applies only to lab queries and is required there.")
    clauses = {"diagnosis":"from conditions where code=?", "drug":"from medications where contains(string_split(drug,' / '),lower(?))", "lab":"from observations where code=? and kind='numeric' and value>?"}
    args = [query.term] if query.above is None else [query.term, query.above]
    with database() as db:
        return result(db.execute("select count(distinct pid) " + clauses[query.field], args).fetchone()[0])

