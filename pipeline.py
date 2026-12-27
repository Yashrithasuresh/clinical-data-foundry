"""Build an isolated clinical release from four local CSV files."""
import hashlib
import hmac
import json
import os
import secrets
import uuid
from pathlib import Path

import duckdb
import typer

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".runtime"
TABLES = ("patients", "conditions", "medications", "observations")
COHORT = """select distinct m.pid from
(select pid, min(day) first_day, arg_min(adult, day) adult from medications
 where contains(string_split(drug,' / '),'metformin') group by pid) m
join conditions c on c.pid=m.pid and c.code='44054006'
join observations o on o.pid=m.pid and o.code='4548-4' and o.unit='%'
where m.adult and o.day>m.first_day and o.value>5.7"""


def token(key, value):
    return hmac.digest(key, value.encode(), "sha256").hex()


def valid_date(col):
    return f"""case when regexp_full_match({col}, '[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}([T ][0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}}([.][0-9]+)?(Z|[+-][0-9]{{2}}:[0-9]{{2}})?)?')
    and try_cast({col} as timestamp) is not null then try_cast(left({col},10) as date) end"""


def build(folder: Path, state: Path = STATE):
    state.mkdir(exist_ok=True, parents=True)
    version = uuid.uuid4().hex
    dest = state / (version + ".duckdb")
    db = duckdb.connect()
    try:
        keyfile = state / "key"
        if not keyfile.exists():
            try:
                with keyfile.open("xb") as out:
                    out.write(secrets.token_bytes(32))
            except FileExistsError:
                pass
        key = keyfile.read_bytes()
        if len(key) != 32:
            raise ValueError("Invalid local pseudonymization key")
        for name in TABLES:
            if not (folder / (name + ".csv")).is_file():
                raise ValueError("Missing required file: " + name + ".csv")
        db.execute("attach ? as release", [str(dest)])
        db.execute("create table release.audit(source varchar, record_number bigint, reason varchar)")
        vocab = json.loads((ROOT / "vocabulary.json").read_text())
        for name, entries in vocab.items():
            db.execute(f"create temp table {name}(code varchar primary key, label varchar)")
            db.executemany(f"insert into {name} values (?,?)", list(entries.items()))
        report = {}
        for name in TABLES:
            path = folder / (name + ".csv")
            with path.open("rb") as f:
                fingerprint = hashlib.file_digest(f, "sha256").hexdigest()
            db.execute("create or replace temp table raw as select ordinality as rn,* exclude(ordinality) from read_csv(?,header=true,all_varchar=true,strict_mode=true,parallel=false) with ordinality", [str(path)])
            cols = [x[0] for x in db.execute("describe raw").fetchall() if x[0] != "rn"]
            required = {"patients":"Id BIRTHDATE DEATHDATE","conditions":"PATIENT START STOP CODE","medications":"PATIENT START STOP CODE","observations":"PATIENT DATE CODE TYPE VALUE UNITS"}[name].split()
            if not set(required)<=set(cols):
                raise ValueError("Missing required column in " + name)
            # Quote column identifiers; deduplicate complete source rows before projection.
            allcols = ",".join('"'+c.replace('"','""')+'"' for c in cols)
            db.execute(f"create or replace temp view ranked as select *,row_number() over(partition by {allcols} order by rn) copy from raw")
            if name == "patients":
                db.execute(f"create or replace temp table checked as select *, {valid_date('BIRTHDATE')} birth,{valid_date('DEATHDATE')} death, case when copy>1 then 'duplicate' when Id is null then 'missing_id' when birth is null or (DEATHDATE is not null and death is null) or death<birth then 'invalid_date' end reason from ranked")
                if db.execute("select count(*) from (select Id from checked where copy=1 and Id is not null group by Id having count(*)>1)").fetchone()[0]:
                    raise ValueError("Conflicting patient records")
                db.execute("create temp table identities(id varchar,pid varchar,offset_days integer,birth date)")
                ids=db.execute("select Id,birth from checked where reason is null").fetchall()
                if ids:
                    db.executemany("insert into identities values (?,?,?,?)",[(i,token(key,i),1+int(token(key,'shift:'+i)[:8],16)%365,b) for i,b in ids])
                db.execute("create table release.patients as select pid, birth+offset_days birth_day, death+offset_days death_day from identities join checked using(id,birth) where reason is null")
            else:
                obs = name=="observations"
                start = valid_date('"DATE"' if obs else '"START"')
                stop = "null::date" if obs else valid_date('"STOP"')
                extras = ""
                join = ""
                reason = ""
                if name=="medications":
                    join="left join drugs v on v.code=r.code"
                    extras=",v.label drug"
                    reason="when drug is null then 'unknown_drug'"
                if obs:
                    join="left join units v on v.code=r.code"
                    extras=""",v.label as canonical_unit, try_cast(r.VALUE as double) num,
                    case when r.code='10834-0' and r.units='g/L' and canonical_unit='g/dL' then num/10
                    when r.code='10834-0' and r.units='g/dL' and canonical_unit='g/L' then num*10 else num end measured"""
                    reason="""when canonical_unit is null then 'unknown_lab'
                    when coalesce(r.units,'')<>canonical_unit and not (r.code='10834-0' and r.units in ('g/L','g/dL') and canonical_unit in ('g/L','g/dL')) then 'unsupported_unit'
                    when r.value is null or lower(r.type) not in ('numeric','text') or r.type is null then 'invalid_value'
                    when lower(r.type)='numeric' and (num is null or not isfinite(num)) then 'invalid_value'"""
                invalid_stop="" if obs else "or (r.STOP is not null and ended is null) or ended<started"
                db.execute(f"""create or replace temp table checked as select r.*,pid,offset_days,birth,{start} started,{stop} ended {extras},
                case when copy>1 then 'duplicate' when pid is null then 'unknown_patient' when r.code is null then 'missing_code'
                when started is null {invalid_stop} then 'invalid_date' {reason} end reason
                from ranked r left join identities i on r.patient=i.id {join}""")
                projection={"conditions":"ended+offset_days end_day","medications":"ended+offset_days end_day, drug, (year(started)-year(birth)-(strftime(started,'%m%d')<strftime(birth,'%m%d'))::int>=18) adult","observations":"canonical_unit as unit, measured as value, case when lower(type)='text' then 'categorical' else 'numeric' end as kind"}[name]
                db.execute(f"create table release.{name} as select pid,code,started+offset_days as day,{projection} from checked where reason is null")
            db.execute("insert into release.audit select ?,rn,reason from checked where reason is not null",[name])
            reasons=dict(db.execute("select reason,count(*) from checked where reason is not null group by reason").fetchall())
            total=db.execute("select count(*) from raw").fetchone()[0]
            kept=db.execute(f"select count(*) from release.{name}").fetchone()[0]
            if kept+sum(reasons.values())!=total:
                raise ValueError("Row reconciliation failed: "+name)
            rules = {"dates_shifted_rows": kept}
            if name == "medications":
                rules["generic_drug_mapped"] = kept
            if name in ("conditions", "medications"):
                rules["open_end_retained"] = db.execute("select count(*) from checked where reason is null and ended is null").fetchone()[0]
            if name == "patients":
                rules["identities_replaced"] = kept
            if name == "observations":
                rules["unit_converted"] = db.execute("select count(*) from checked where reason is null and coalesce(units,'')<>canonical_unit").fetchone()[0]
            report[name]={"input":total,"accepted":kept,"reasons":reasons,"rules":rules,"sha256":fingerprint}
        db.execute("use release")
        # Independently express eligibility on restored calendar days without the stored adult flag.
        baseline = """select distinct m.pid from
            (select pid,min(day) as first_shifted from medications where contains(string_split(drug,' / '),'metformin') group by pid) m
            join identities i using(pid) join observations o on o.pid=m.pid
            where exists(select 1 from conditions c where c.pid=m.pid and c.code='44054006')
            and i.birth + interval 18 year <= m.first_shifted-i.offset_days
            and o.code='4548-4' and o.unit='%' and o.value>5.7 and o.day-i.offset_days>m.first_shifted-i.offset_days"""
        # Use the same documented March 1 birthday convention for Feb 29 births.
        baseline = baseline.replace("i.birth + interval 18 year <= m.first_shifted-i.offset_days",
            "strftime(m.first_shifted-i.offset_days,'%Y%m%d')::int-strftime(i.birth,'%Y%m%d')::int >= 180000")
        if set(db.execute(baseline).fetchall()) != set(db.execute(COHORT).fetchall()):
            raise ValueError("Cohort membership changed during verification")
        db.execute("create table manifest as select ? version,? report",[version,json.dumps(report)])
        db.close()
        pointer=state/(version+".tmp")
        pointer.write_text(version,encoding="ascii")
        os.replace(pointer,state/"active")
        return version
    finally:
        db.close()


def main(data_dir: Path = typer.Option(..., "--data-dir")):
    try:
        print("Published release", build(data_dir))
    except (ValueError, OSError, duckdb.Error) as exc:
        # Parser errors can contain raw CSV lines.
        typer.echo(str(exc) if isinstance(exc,ValueError) else f"Ingestion failed ({type(exc).__name__}); check file structure and storage.",err=True)
        raise typer.Exit(1)


if __name__ == "__main__":
    typer.run(main)


