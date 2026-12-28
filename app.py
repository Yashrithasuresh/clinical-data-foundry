import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from demo_data import write_demo
from contextlib import asynccontextmanager, contextmanager
from typing import Literal
import duckdb
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from pipeline import STATE, ROOT, COHORT, build

HOSTED = os.getenv("RENDER") == "true"
release_path = Path(os.getenv("AGGREGATE_RELEASE_PATH", "/etc/secrets/aggregate_release.json"))
PUBLIC = json.loads(release_path.read_text(encoding="utf-8-sig")) if HOSTED else None
if HOSTED:
    STATE = STATE / "hosted-demo"


@asynccontextmanager
async def lifespan(application):
    if HOSTED:
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            write_demo(folder)
            build(folder, STATE)
    yield


app = FastAPI(title="Clinical Data Foundry", lifespan=lifespan)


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


@app.head("/", include_in_schema=False)
@app.get("/")
def dashboard():
    return FileResponse(ROOT / "index.html")


@app.get("/api/release")
def release():
    if PUBLIC:
        return {"hosted_demo": False, "version": PUBLIC["version"], "sources": PUBLIC["sources"]}
    with database() as db:
        version, report = db.execute("select * from manifest").fetchone()
        return {"hosted_demo": HOSTED, "version": version, "sources": json.loads(report)}


@app.get("/api/research")
def research(above: float = 5.7):
    if PUBLIC:
        return band_count(PUBLIC["groups"]["study"], above)
    with database() as db:
        return result(db.execute("select count(*) from (" + COHORT.replace("o.value>5.7", "o.value>?") + ")", [above]).fetchone()[0])


def band_count(bands, threshold):
    if threshold not in [cut for cut, _ in bands if cut is not None]:
        raise HTTPException(422, "Choose one of the published thresholds for this measurement.")
    return result(sum(size for cut, size in bands if cut is not None and cut >= threshold))


@app.get("/api/options")
def options():
    if not PUBLIC:
        return {"public": False}
    groups = PUBLIC["groups"]
    return {"public": True, "diagnosis": sorted(groups["diagnosis"]), "drug": sorted(groups["drug"]),
            "lab": {code:[cut for cut, _ in bands if cut is not None] for code,bands in groups["lab"].items()},
            "study": [cut for cut, _ in groups["study"] if cut is not None]}


@app.get("/api/validation")
def validation():
    if not HOSTED:
        raise HTTPException(404, "Run pytest for the local validation fixture.")
    with database() as db:
        return {"dataset":"Separate synthetic validation fixture", "decisions":dict(db.execute(
            "select reason,count(*) from audit group by reason").fetchall())}


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)
    field: Literal["diagnosis", "drug", "lab"]
    term: str = Field(min_length=1, max_length=100)
    above: float | None = None


@app.post("/api/count")
def count(query: Query):
    if (query.field == "lab") != (query.above is not None):
        raise HTTPException(422, "A numerical threshold applies only to lab queries and is required there.")
    if PUBLIC:
        groups = PUBLIC["groups"]
        if query.field == "lab":
            return band_count(groups["lab"].get(query.term, []), query.above)
        return result(groups[query.field].get(query.term.lower(), 0))
    clauses = {"diagnosis":"from conditions where code=?", "drug":"from medications where contains(string_split(drug,' / '),lower(?))", "lab":"from observations where code=? and kind='numeric' and value>?"}
    args = [query.term] if query.above is None else [query.term, query.above]
    with database() as db:
        return result(db.execute("select count(distinct pid) " + clauses[query.field], args).fetchone()[0])

