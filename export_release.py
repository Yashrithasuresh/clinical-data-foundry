"""Export aggregate counts only. Never export patient identifiers or raw lab values."""
import json
from pathlib import Path
import duckdb
from pipeline import ROOT, STATE, COHORT

# Public cut points are fixed independently of any individual's result.
CUTS = [5.7, 7, 10, 0, 1, 5, 6, 8, 20, 50, 100, 150, 200, 500, 999]


def bands(values):
    """Split only when both resulting groups have at least ten patients."""
    segments = [(None, values)]
    for cut in CUTS:
        updated = []
        for lower, group in segments:
            left = [v for v in group if v <= cut]
            right = [v for v in group if v > cut]
            if min(len(left), len(right)) >= 10:
                updated.extend([(lower, left), (cut, right)])
            else:
                updated.append((lower, group))
        segments = updated
    return [[lower, len(group)] for lower, group in segments if len(group) >= 10]


def export():
    version = (STATE / "active").read_text().strip()
    with duckdb.connect(str(STATE / (version + ".duckdb")), read_only=True) as db:
        report = json.loads(db.execute("select report from manifest").fetchone()[0])
        groups = {}
        for key, query in {
            "diagnosis": "select code,count(distinct pid) n from conditions group by code having n>=10",
            "drug": "select ingredient,count(distinct pid) n from (select pid,unnest(string_split(drug,' / ')) ingredient from medications) group by ingredient having n>=10",
        }.items():
            groups[key] = dict(db.execute(query).fetchall())
        maxima = {}
        for code, value in db.execute("select code,max(value) from observations where kind='numeric' group by code,pid").fetchall():
            maxima.setdefault(code, []).append(value)
        groups["lab"] = {code: b for code, vals in maxima.items() if (b:=bands(vals)) and len(b)>1}
        study = db.execute("""with first_rx as (
          select pid,min(day) first_day,arg_min(adult,day) adult from medications
          where contains(string_split(drug,' / '),'metformin') group by pid)
          select max(o.value) from first_rx m join observations o on o.pid=m.pid
          where m.adult and o.day>m.first_day and o.code='4548-4' and o.unit='%'
          and exists(select 1 from conditions c where c.pid=m.pid and c.code='44054006')
          group by m.pid""").fetchall()
        groups["study"] = bands([r[0] for r in study])
        if 5.7 not in dict(groups["study"]):
            raise ValueError("Default study cut cannot be safely released in bands")
        if sum(n for cut,n in groups["study"] if cut is not None and cut>=5.7)!=db.execute("select count(*) from ("+COHORT+")").fetchone()[0]:
            raise ValueError("Published aggregate differs from patient-level SQL")
    (ROOT/"aggregate_release.json").write_text(json.dumps(dict(version=version,sources=report,groups=groups),sort_keys=True),encoding="utf8")


if __name__=="__main__":
    export()
