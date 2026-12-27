import csv
import json
import duckdb
import pytest
from fastapi.testclient import TestClient
import app
from pipeline import build, COHORT


@pytest.fixture
def release(tmp_path, monkeypatch):
    folder = tmp_path / "source"
    folder.mkdir()
    def write(name, header, records):
        with (folder / (name + ".csv")).open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header.split())
            writer.writerows(records)
    ids = [f"synthetic-{i}" for i in range(12)]
    write("patients","Id BIRTHDATE DEATHDATE",[(i,"2000-03-01" if i!=ids[-1] else "2000-03-02","") for i in ids])
    write("medications","PATIENT CODE START STOP",[(i,"860975","2018-03-01","") for i in ids])
    write("conditions","PATIENT CODE START STOP",[(i,"44054006","2019-01-01","") for i in ids])
    good = [(i,"4548-4","2018-03-02","numeric","6","%") for i in ids[:10]+ids[-1:]]
    write("observations","PATIENT CODE DATE TYPE VALUE UNITS",good+[good[0],
        (ids[0],"4548-4","2018-02-30","numeric","6","%"),
        (ids[0],"4548-4","2018-03-02","numeric","6","kg"),
        ("absent","4548-4","2018-03-02","numeric","6","%"),
        (ids[10],"4548-4","2018-03-01","numeric","6","%"),
        (ids[10],"4548-4","2018-03-02","numeric","5.7","%")])
    state=tmp_path/"out"
    version=build(folder,state)
    monkeypatch.setattr(app,"STATE",state)
    return state,version,folder


def test_bad_inputs_and_boundaries(release):
    state,version,_=release
    with duckdb.connect(str(state/(version+".duckdb")),read_only=True) as db:
        reasons=dict(db.execute("select reason,count(*) from audit group by reason").fetchall())
        assert reasons=={"duplicate":1,"unsupported_unit":1,"unknown_patient":1,"invalid_date":1}
        assert len(db.execute(COHORT).fetchall())==10
        assert db.execute("select count(*) from medications where day='2018-03-01'").fetchone()[0]==0
    client=TestClient(app.app)
    assert client.get("/api/research").json()=={"status":"released","count":10}
    assert client.post("/api/count",json={"field":"lab","term":"4548-4","above":99}).json()=={"status":"suppressed"}
    assert client.post("/api/count",json={"field":"drug","term":"metformin"}).json()["count"]==12
    assert client.post("/api/count",json={"field":"lab","term":"4548-4"}).status_code==422
    assert app.result(9)==app.result(0)


def test_failed_release_preserves_previous(release):
    state,version,folder=release
    (folder/"patients.csv").write_text("Id,invalid\n")
    with pytest.raises(ValueError,match="Missing required column"):
        build(folder,state)
    assert (state/"active").read_text()==version

