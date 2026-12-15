"""Reconcile exact domain workloads and scores, including invalid predictions."""
import argparse
import json
from pathlib import Path
from protocol import manifest,digest,write_json,bank,score,majority

SPLITS=("audit","shift")
def checked(s,rows,allow_invalid):
    if s.get("total")!=len(rows): raise ValueError("wrong denominator")
    if s.get("invalid") is True:
        if not allow_invalid or s.get("correct") is not None: raise ValueError("invalid failure score")
        return
    if score([y for _,y in rows],s["observed"])!=s: raise ValueError("score mismatch")

def validate(r,m):
    if r["experiment"]!=m["experiment"] or r["manifest"]!=digest(m) or r["commit"]!=m["snapshot"] or r["status"]!="executed":
        raise ValueError("provenance or execution mismatch")
    expected={s["task"]:s for s in bank(r["seed"],m)}
    actual={}
    for row in r["rows"]:
        key=row["task"]
        if key in actual or key not in expected: raise ValueError("unexpected task")
        spec=expected[key]
        if any(row[k]!=v for k,v in spec.items()): raise ValueError("workload mismatch")
        if row["root"]!=r["root"]: raise ValueError("parent mismatch")
        if type(row["calls"]) is not int or not 0<=row["calls"]<=m["calls_per_trial"]:
            raise ValueError("call budget mismatch")
        if len(row["candidates"])>m["proposal_limit"]: raise ValueError("proposal limit mismatch")
        if row["status"] not in ("evaluated","invalid_solver"): raise ValueError("invalid status")
        for k in SPLITS:
            rows=spec["cases"][k]
            checked(row["control"][k],rows,False)
            if row["control"][k]!=score([y for _,y in rows],[majority(spec["cases"]["train"])]*len(rows)):
                raise ValueError("control mismatch")
        if row["status"]=="evaluated":
            for k in SPLITS:
                checked(row["before"][k],spec["cases"][k],True)
                checked(row["after"][k],spec["cases"][k],True)
            if row["selected"] not in {row["root"],*(c["source"] for c in row["candidates"] if c.get("selected_at_evaluation"))}:
                raise ValueError("unknown selected candidate")
        actual[key]=row
    if set(actual)!=set(expected): raise ValueError("missing task")
    return actual

def summarize(root,m):
    reports={}
    errors=[]
    for p in sorted(root.rglob("report.json")):
        try:
            r=json.loads(p.read_text())
            seed=r["seed"]
            if seed not in m["seeds"] or seed in reports: raise ValueError("unexpected seed")
            reports[seed]=validate(r,m)
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(str(p)+": "+str(exc))
    missing=sorted(set(m["seeds"])-set(reports))
    results=[]
    n=m["samples_per_split"]
    for task in m["tasks"]:
        rows=[r[task] for r in reports.values()]
        record={"task":task,"trials":len(rows),"attempted":n*len(rows),
                "calls":sum(r["calls"] for r in rows),"rewrite_failures":sum("rewrite_error" in r for r in rows)}
        for split in SPLITS:
            valid=[r for r in rows if r["status"]=="evaluated" and r["after"][split]["correct"] is not None]
            record[split]={"before":sum((r.get("before",{}).get(split,{}).get("correct") or 0) for r in rows),
                           "after":sum(r["after"][split]["correct"] for r in valid),
                           "control":sum(r["control"][split]["correct"] for r in rows),
                           "valid_cases":n*len(valid),"mastered":sum(r["after"][split]["correct"]==n for r in valid)}
        results.append(record)
    return {"experiment":m["experiment"],"complete":not(missing or errors),"replicas":len(reports),
            "missing":missing,"errors":errors,"rows":results,
            "interpretation":"Independent one-step trials with fixed bootstrap, not cross-task transfer. Some operations (including path and game) are supplied in the bootstrap. Shift results test reuse of a selected task program, not discovery of new algorithms. Invalid predictions count as zero correct with coverage disclosed."}

def markdown(s):
    lines=["# Genesis G: cross-domain and distribution-shift evidence","",
           f"Replicas: {s['replicas']}; complete: {s['complete']}.","",
           "| Task | Ordinary before | Ordinary after | Shift before | Shift after | Shift valid | Shift control | Calls |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in s["rows"]:
        n=r["attempted"]
        a,b=r["audit"],r["shift"]
        lines.append(f"| {r['task']} | {a['before']}/{n} | {a['after']}/{n} | {b['before']}/{n} | {b['after']}/{n} | {b['valid_cases']}/{n} | {b['control']}/{n} | {r['calls']} |")
    lines+=["",s["interpretation"],"",f"Missing: {s['missing']}; errors: {s['errors']}."]
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    s=summarize(a.input,manifest())
    write_json(a.output/"summary.json",s)
    md=markdown(s)
    (a.output/"summary.md").write_text(md,encoding="utf-8")
    print(md)
    return 0 if s["complete"] else 1

if __name__=="__main__":
    raise SystemExit(main())
