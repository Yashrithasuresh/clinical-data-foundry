"""Small synthetic dataset shared by the hosted walkthrough and regression tests."""
import csv


def write_demo(folder):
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
