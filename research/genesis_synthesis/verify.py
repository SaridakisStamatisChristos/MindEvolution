"""Reconcile archived primary aggregate excerpts, not certify raw experiment correctness."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

def require(test, message):
    if not test:
        raise ValueError(message)

def frac(s):
    a,b=map(int,s.split("/"))
    require(0<=a<=b,"invalid score")
    return a,b

def total(values):
    pairs=[frac(x) for x in values]
    return [sum(x[0] for x in pairs),sum(x[1] for x in pairs)]

def verify():
    ledger=json.loads((HERE/"evidence/ledger.json").read_text())
    runs=ledger["runs"]
    require([x["campaign"] for x in runs]==["A","BCD","E","F","G","H","I"],"campaign coverage")
    require(len({x["run_id"] for x in runs})==7,"unique runs")
    require(len({x["aggregate_job_id"] for x in runs})==7,"unique aggregate jobs")
    require([x["successful_jobs"] for x in runs]==[15,10,4,4,4,7,4],"job counts")
    data={}
    for run in runs:
        require(re.fullmatch(r"[a-f0-9]{40}",run["head_sha"]),"commit shape")
        log=(ROOT/run["excerpt"]).read_text()
        require("errors: []" in log and "Missing: []" in log,"incomplete summary")
        require("True." in log,"missing completion")
        data[run["campaign"]]=[list(map(str.strip,line[line.index("|")+1:].split("|")[:-1]))
            for line in log.splitlines() if "|" in line]
    a={e:total(row[3] for row in data["A"] if row[0]==e) for e in ["V1","V2","V3"]}
    require(a=={"V1":[96,96],"V2":[80,96],"V3":[82,96]},"A mismatch")
    b={e:{key:total(row[index] for row in data["BCD"] if row[0]==e)
           for key,index in [("audit",3),("shift",5)]} for e in ["V1","V2","V3"]}
    require(b=={"V1":{"audit":[70,288],"shift":[68,288]},"V2":{"audit":[30,288],"shift":[37,288]},"V3":{"audit":[121,288],"shift":[118,288]}},"BCD mismatch")
    e={row[0]:row[1:] for row in data["E"] if row[0] in ("initial","generated")}
    require(e["initial"][0]=="24/24" and e["initial"][2]=="168/192" and e["generated"][0]=="23/24" and e["generated"][2]=="80/184","E mismatch")
    require(e["generated"][-1]=="1","reward discrepancy")
    f=data["F"]
    require(len(f)==12 and total(row[4] for row in f)==[144,288],"F mismatch")
    require(sum(int(row[-1]) for row in f)==396,"F calls")
    g=data["G"]
    require(len(g)==8 and total(row[2] for row in g)==[169,192] and total(row[4] for row in g)==[168,192],"G mismatch")
    h=data["H"]
    require(len(h)==3 and total(row[6] for row in h)==[216,252] and total(row[7] for row in h)==[252,252],"H live mismatch")
    require(all(row[2:6]==["12/12"]*4 and row[-1]=="12/12" for row in h),"H coverage")
    i=data["I"]
    final=[row for row in i if row[1]=="24"]
    require(len(i)==9 and len(final)==3 and sum(int(row[1]) for row in final)==72,"I trials")
    require(all(row[2:7]==["2","2","22","2","7"] for row in final),"I saturation")
    require(sum(int(row[-1]) for row in i)==348,"I calls")
    require("Distinct global sources: 2; distinct source/status/group sequences: 1." in (HERE/"evidence/I.log").read_text(),"I global diversity")
    return {"scope":"archived aggregate reconciliation only","jobs":sum(x["successful_jobs"] for x in runs),"A":a,"BCD":b,
            "E":{"initial":[168,192],"generated_valid":[80,184],"generated_attempted":[80,192]},
            "F":[144,288],"G":{"audit":[169,192],"shift":[168,192]},
            "H":{"before":[216,252],"after":[252,252]},"I":{"trials":72,"duplicate_entries":66,"distinct_sources":2}}

if __name__=="__main__":
    print(json.dumps(verify(),indent=2,sort_keys=True))
