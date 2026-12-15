"""Validate exact pilot coverage and report per-edition results without pooling unlike tasks."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import statistics
from pilot import load_manifest,identity,write_json

def summarize(root,manifest):
    expected={(e["id"],s):e["sha"] for e in manifest["editions"] for s in manifest["seeds"]}
    records={}
    errors=[]
    for path in sorted(root.rglob("report.json")):
        try:
            row=json.loads(path.read_text())
            key=(row["edition"],row["seed"])
            if key not in expected or key in records or row["commit"]!=expected[key] or row["manifest"]!=identity(manifest):
                raise ValueError("unexpected, duplicate or unpinned report")
            if row["experiment"]!=manifest["experiment"] or row["status"] not in ("executed","failed"):
                raise ValueError("wrong experiment or status")
            if type(row["records"]) is not list:
                raise ValueError("invalid records")
            records[key]=row
        except (ValueError,TypeError,KeyError) as exc:
            errors.append(str(path)+": "+str(exc))
    missing=sorted(set(expected)-set(records))
    summaries={}
    for e in manifest["editions"]:
        edition=e["id"]
        replicas=[]
        for seed in manifest["seeds"]:
            row=records.get((edition,seed))
            if row is None:
                continue
            before=after=total=positive=zero=negative=invalid=0
            valid_rows=[]
            for item in row["records"]:
                a,b=item.get("before"),item.get("after")
                if item.get("trial",{}).get("valid") is False or not a or not b:
                    invalid+=1
                    continue
                try:
                    x,y,n=a["correct"],b["correct"],a["total"]
                    if any(type(z) is not int for z in (x,y,n,b["total"])) or not 0<=x<=n or not 0<=y<=n or n<1 or b["total"]!=n:
                        raise ValueError("malformed score")
                except (KeyError,ValueError,TypeError):
                    invalid+=1
                    errors.append("invalid score: "+edition+"/"+str(seed))
                    continue
                before+=x
                after+=y
                total+=n
                positive+=int(y>x)
                zero+=int(y==x)
                negative+=int(y<x)
                valid_rows.append({"task":item["task"],"workload":item["workload"],"before":x,"after":y,"total":n})
            replicas.append({"seed":seed,"execution":row["status"],"before":before,"after":after,"total":total,
                             "improved":positive,"unchanged":zero,"regressed":negative,"invalid":invalid,
                             "seconds":row["seconds"],"runtime_image":row["runtime_image"],"rows":valid_rows,
                             "error":row.get("error")})
        rates=[r["after"]/r["total"] for r in replicas if r["total"] and r["execution"]=="executed"]
        summaries[edition]={"scope":e["scope"],"replicas":replicas,
                            "mean_replica_accuracy":statistics.mean(rates) if rates else None}
    paired=[]
    for seed in manifest["seeds"]:
        by_edition={}
        for edition in ("V1","V2","V3"):
            replica=next((x for x in summaries[edition]["replicas"] if x["seed"]==seed),None)
            if replica and replica["execution"]=="executed":
                by_edition[edition]={r["task"]:r for r in replica["rows"]}
        if len(by_edition)!=3:
            continue
        for task in sorted(set.intersection(*(set(v) for v in by_edition.values()))):
            rows={e:v[task] for e,v in by_edition.items()}
            if len({(x["workload"],x["total"]) for x in rows.values()})!=1:
                errors.append("noncomparable workload: "+task+"/"+str(seed))
                continue
            paired.append({"seed":seed,"task":task,"workload":rows["V1"]["workload"],
                           "total":rows["V1"]["total"],"scores":{e:{"before":v["before"],"after":v["after"]} for e,v in rows.items()}})
    failed=[list(k) for k,r in records.items() if r["status"]!="executed"]
    return {"experiment":manifest["experiment"],"expected":len(expected),"received":len(records),
            "missing":[list(k) for k in missing],"failed":failed,"errors":errors,
            "execution_complete":not(missing or failed or errors),"editions":summaries,"matched_integer_tasks":paired,
            "interpretation":"V1–V3 matched integer tasks only; equal advisory search budget is not equal compute. V4–V7 differ in scope. V5 is a supplied reference, V6/V7 use predefined architectural hypotheses. No cross-edition grand score or claim of emergence."}

def markdown(s):
    lines=["# Genesis pilot evidence","",f"Reports received: {s['received']}/{s['expected']}. Execution complete: {s['execution_complete']}.","",
           "| Edition | Seed | Before | After | Improved / flat / regressed | Invalid | Seconds |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for edition,v in s["editions"].items():
        for r in v["replicas"]:
            lines.append(f"| {edition} | {r['seed']} | {r['before']}/{r['total']} | {r['after']}/{r['total']} | {r['improved']} / {r['unchanged']} / {r['regressed']} | {r['invalid']} | {r['seconds']:.2f} |")
    lines+=["","## Matched integer task outcomes","",
            "| Seed | Task | V1 | V2 | V3 |","|---|---|---:|---:|---:|"]
    for p in s["matched_integer_tasks"]:
        vals=[f"{p['scores'][e]['after']}/{p['total']}" for e in ("V1","V2","V3")]
        lines.append(f"| {p['seed']} | {p['task']} | "+" | ".join(vals)+" |")
    lines+=["",s["interpretation"],"",f"Missing: {s['missing']}; failed: {s['failed']}; errors: {s['errors']}."]
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    s=summarize(a.input,load_manifest())
    write_json(a.output/"summary.json",s)
    report=markdown(s)
    (a.output/"summary.md").write_text(report)
    print(report)
    return 0 if s["execution_complete"] else 1

if __name__=="__main__":
    raise SystemExit(main())
