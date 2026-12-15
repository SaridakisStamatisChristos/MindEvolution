"""Check preregistered coverage, retain invalid evaluations, and compare paired tasks."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import statistics
from workloads import manifest, digest, write_json, make_workloads, control

SPLITS=("audit","shift")
def checked_score(s,rows,*,invalid_ok):
    n=len(rows)
    if type(s) is not dict or type(s.get("total")) is not int or s["total"]!=n:
        raise ValueError("invalid score denominator")
    if s.get("invalid") is True:
        if not invalid_ok or s.get("correct") is not None:
            raise ValueError("invalid failure score")
        return {"correct":0,"valid":0,"total":n,"invalid":True}
    k=s.get("correct")
    if type(k) is not int or not 0<=k<=n:
        raise ValueError("invalid correctness count")
    mm=s.get("mismatches")
    if type(mm) is not list or len(mm)!=n-k:
        raise ValueError("missing counterexamples")
    expected={tuple(x):y for x,y in rows}
    seen=set()
    absolute_error=0
    for e in mm:
        x=tuple(e["input"])
        y=e["expected"]
        a=e["observed"]
        if x in seen or x not in expected or expected[x]!=y or type(a) is not int or a==y:
            raise ValueError("invalid counterexample")
        seen.add(x)
        absolute_error+=abs(y-a)
    if s.get("absolute_error")!=absolute_error:
        raise ValueError("error total mismatch")
    return {"correct":k,"valid":n,"total":n,"invalid":False}

def summarize(root,m):
    expected={(e["id"],s):e["sha"] for e in m["editions"] for s in m["seeds"]}
    found={}
    errors=[]
    for path in sorted(root.rglob("report.json")):
        try:
            r=json.loads(path.read_text())
            key=(r["edition"],r["seed"])
            if key not in expected or key in found or r["commit"]!=expected[key] or r["manifest"]!=digest(m):
                raise ValueError("unexpected, duplicate or unpinned report")
            if r["experiment"]!=m["experiment"] or r["status"]!="executed":
                raise ValueError("experiment did not complete: "+str(r.get("error","unknown")))
            bank=make_workloads(key[1])
            saved=json.loads((path.parent/"workloads.json").read_text())
            if saved!=bank:
                raise ValueError("workload archive mismatch")
            rows=r["rows"]
            if type(rows) is not list or sorted(row["task"] for row in rows)!=m["tasks"]:
                raise ValueError("incomplete or duplicate task records")
            validated={}
            for row in rows:
                task=row["task"]
                data=bank[task]
                if row["workload"]!=digest(data) or row["control"]!=control(data):
                    raise ValueError("workload or control mismatch")
                values={mode:{s:checked_score(row[mode][s],data[s],invalid_ok=mode!="control")
                              for s in SPLITS} for mode in ("baseline","selected","control")}
                if type(row["calls"]) is not int or row["calls"]<0:
                    raise ValueError("invalid runner accounting")
                validated[task]={"scores":values,"calls":row["calls"],"seconds":row["seconds"],
                                 "accepted":row["accepted"],"source":row["source"]}
            found[key]={"rows":validated,"seconds":r["seconds"],"runtime_image":r["runtime_image"]}
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(str(path)+": "+str(exc))
    missing=sorted(set(expected)-set(found))
    results={}
    for edition in [e["id"] for e in m["editions"]]:
        replicas=[]
        for seed in m["seeds"]:
            r=found.get((edition,seed))
            if r is None:
                continue
            totals={}
            for s in SPLITS:
                totals[s]={mode:{metric:sum(v["scores"][mode][s][metric] for v in r["rows"].values())
                                  for metric in ("correct","valid","total")}
                           for mode in ("baseline","selected","control")}
            replicas.append({"seed":seed,"totals":totals,**r})
        results[edition]={"replicas":replicas,
            "mean_accuracy":{s:statistics.mean([r["totals"][s]["selected"]["correct"]/r["totals"][s]["selected"]["total"] for r in replicas]) if replicas else None for s in SPLITS},
            "total_calls":sum(v["calls"] for r in replicas for v in r["rows"].values())}
    paired=[]
    for seed in m["seeds"]:
        if not all((e["id"],seed) in found for e in m["editions"]):
            continue
        for task in m["tasks"]:
            row={"seed":seed,"task":task}
            for e in m["editions"]:
                row[e["id"]]=found[(e["id"],seed)]["rows"][task]["scores"]["selected"]
            row["control"]=found[("V1",seed)]["rows"][task]["scores"]["control"]
            paired.append(row)
    return {"experiment":m["experiment"],"expected":len(expected),"received":len(found),"missing":[list(k) for k in missing],
            "errors":errors,"execution_complete":not(missing or errors),"results":results,"paired":paired,
            "interpretation":"Invalid predictions count as zero correct in the attempted-case denominator; valid coverage is reported separately. V2 and V3 share a fixed qualification protocol for this experiment, unlike pilot A. Equal advisory search budget is not equal compute. Three seeds are descriptive, not strong statistical evidence."}

def markdown(s):
    lines=["# Genesis B–D: matched generalization evidence","",
           f"Reports verified: {s['received']}/{s['expected']}; execution complete: {s['execution_complete']}.","",
           "| Edition | Seed | Audit before | Audit after | Shift before | Shift after | Shift valid | Control shift | Calls |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    def fmt(x): return f"{x['correct']}/{x['total']}"
    for e,v in s["results"].items():
        for r in v["replicas"]:
            a,h=r["totals"]["audit"],r["totals"]["shift"]
            calls=sum(v["calls"] for v in r["rows"].values())
            lines.append(f"| {e} | {r['seed']} | {fmt(a['baseline'])} | {fmt(a['selected'])} | {fmt(h['baseline'])} | {fmt(h['selected'])} | {h['selected']['valid']}/{h['selected']['total']} | {fmt(h['control'])} | {calls} |")
    lines+=["","## Per-task totals across complete matched replicas","",
            "| Task | V1 audit / shift | V2 audit / shift | V3 audit / shift | Control audit / shift |",
            "|---|---|---|---|---|"]
    for task in sorted({p["task"] for p in s["paired"]}):
        rows=[p for p in s["paired"] if p["task"]==task]
        values=[]
        for e in ("V1","V2","V3","control"):
            values.append(" / ".join(f"{sum(p[e][z]['correct'] for p in rows)}/{sum(p[e][z]['total'] for p in rows)}" for z in SPLITS))
        lines.append("| "+task+" | "+" | ".join(values)+" |")
    lines+=["",s["interpretation"],"",f"Missing: {s['missing']}; errors: {s['errors']}."]
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    s=summarize(a.input,manifest())
    write_json(a.output/"summary.json",s)
    md=markdown(s)
    (a.output/"summary.md").write_text(md,encoding="utf-8")
    print(md)
    return 0 if s["execution_complete"] else 1

if __name__=="__main__":
    raise SystemExit(main())
