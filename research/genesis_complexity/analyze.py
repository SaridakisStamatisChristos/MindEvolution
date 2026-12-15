"""Check paired workloads, coverage and exact external scores."""
import argparse
import json
from pathlib import Path
from protocol import manifest,digest,write_json,bank,score,majority

def validate(r,m):
    if r["experiment"]!=m["experiment"] or r["manifest"]!=digest(m) or r["commit"]!=m["snapshot"] or r["status"]!="executed":
        raise ValueError("provenance or execution mismatch")
    expected={(x["axis"],x["level"]):x for x in bank(r["seed"],m)}
    actual={}
    for row in r["rows"]:
        key=(row["axis"],row["level"])
        if key in actual or key not in expected: raise ValueError("unexpected row")
        spec=expected[key]
        if any(row[k]!=v for k,v in spec.items()): raise ValueError("workload mismatch")
        if row["root"]!=r["root"]: raise ValueError("parent mismatch")
        if type(row["calls"]) is not int or not 0<=row["calls"]<=m["calls_per_world"]:
            raise ValueError("execution budget mismatch")
        if len(row["candidates"])>m["proposal_limit"]: raise ValueError("proposal limit mismatch")
        if row["status"] not in ("evaluated","invalid_solver"): raise ValueError("invalid status")
        cases=spec["cases"]
        y=[v for _,v in cases["audit"]]
        if row["control"]!=score(y,[majority(cases["train"])]*len(y)):
            raise ValueError("control mismatch")
        if row["status"]=="evaluated":
            for k in ("before","after"):
                if score(y,row[k]["observed"])!=row[k]: raise ValueError("score mismatch")
            if row["gain"]!=row["after"]["correct"]-row["before"]["correct"]:
                raise ValueError("gain mismatch")
            if row["selected"] not in {row["root"],*(c["source"] for c in row["candidates"] if c.get("selected_at_evaluation"))}:
                raise ValueError("unknown selected candidate")
        actual[key]=row
    if set(actual)!=set(expected): raise ValueError("missing workload")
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
    rows=[]
    n=m["samples_per_split"]
    for axis,levels in m["axes"].items():
        for level in levels:
            group=[r[(axis,level)] for r in reports.values()]
            valid=[r for r in group if r["status"]=="evaluated"]
            rows.append({"axis":axis,"level":level,"valid":len(valid),"trials":len(group),
                         "before":sum(r["before"]["correct"] for r in valid),
                         "after":sum(r["after"]["correct"] for r in valid),
                         "control":sum(r["control"]["correct"] for r in group),
                         "attempted":n*len(group),"valid_cases":n*len(valid),
                         "mastered":sum(r["after"]["correct"]==n for r in valid),
                         "positive":sum(r["gain"]>0 for r in valid),"flat":sum(r["gain"]==0 for r in valid),
                         "negative":sum(r["gain"]<0 for r in valid),
                         "calls":sum(r["calls"] for r in group),
                         "rewrite_failures":sum("rewrite_error" in r for r in group)})
    return {"experiment":m["experiment"],"complete":not(missing or errors),"replicas":len(reports),
            "missing":missing,"errors":errors,"rows":rows,
            "interpretation":"Paired latent inputs; fixed root and one proposal round per task. Structural scales are not complexity classes. Invalid trials count as zero correct in attempted denominator; coverage reported separately. Three seeds are descriptive."}

def markdown(s):
    lines=["# Genesis F: structural scaling","",f"Replicas: {s['replicas']}; complete: {s['complete']}.","",
           "| Axis | Level | Valid/trials | Before | After | Majority | Mastered | Calls |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in s["rows"]:
        lines.append(f"| {r['axis']} | {r['level']} | {r['valid']}/{r['trials']} | {r['before']}/{r['attempted']} | {r['after']}/{r['attempted']} | {r['control']}/{r['attempted']} | {r['mastered']} | {r['calls']} |")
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
