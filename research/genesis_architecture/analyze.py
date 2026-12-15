"""Check architecture provenance, observed outputs and live-state preservation."""
import argparse
import hashlib
import json
from pathlib import Path
from protocol import manifest,digest,write_json,specification,scores,changes,records,canonical

def validate(r,m,folder):
    e=next((x for x in m["editions"] if x["id"]==r["edition"]),None)
    if e is None or r["seed"] not in m["seeds"] or r["commit"]!=e["sha"] or r["experiment"]!=m["experiment"] or r["manifest"]!=digest(m) or r["status"]!="executed":
        raise ValueError("provenance or execution mismatch")
    expected={(task,v) for task in m["tasks"] for v in e["variants"]}
    seen=set()
    for row in r["rows"]:
        key=(row["task"],row["variant"])
        if key not in expected or key in seen: raise ValueError("unexpected trial")
        seen.add(key)
        spec=specification(r["seed"],row["task"])
        if row["workload"]!=digest(spec) or row["root"]!=r["root"] or row["active_unchanged"] is not True:
            raise ValueError("workload/parent/activation mismatch")
        if scores(spec["live_expected"],row["live_before"]["observed"])!=row["live_before"]:
            raise ValueError("baseline score mismatch")
        if row["status"] not in ("invalid","unchanged","evaluated"): raise ValueError("status mismatch")
        if row["status"]!="evaluated": continue
        if scores(spec["live_expected"],row["live_after"]["observed"])!=row["live_after"]:
            raise ValueError("live score mismatch")
        src=json.loads((folder/(row["task"]+"-"+str(row["variant"])+"-source.json")).read_text())
        delta=changes(src["parent"],src["candidate"])
        def source_digest(data):
            return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        if source_digest(src["parent"])!=r["root"] or source_digest(src["candidate"])!=row["source"] or src["source"]!=row["source"] or any(row[k]!=v for k,v in delta.items()):
            raise ValueError("source diff mismatch")
        q=row["qualification"]
        if q["source"]!=row["source"] or q["old"]!=row["baseline"] or any(q[k]!=v for k,v in delta.items()):
            raise ValueError("qualification mismatch")
        if (canonical(records(q["migrated_state"]))==canonical({"persist":spec["seed_value"]}))!=row["migration_preserved"]:
            raise ValueError("migration evidence mismatch")
        if (canonical(records(row["final_state"]))==canonical(spec["final_records"]))!=row["final_state_preserved"]:
            raise ValueError("final state mismatch")
        for split in ("train","holdout","audit"):
            n=sum(len(x["events"]) for x in spec["suite"][split])
            for side in ("old","new"):
                s=q[side][split]
                if type(s["correct"]) is not int or not 0<=s["correct"]<=n or s["total"]!=n:
                    raise ValueError("qualification score mismatch")
        if q["gain"]!=sum(q["new"][k]["correct"]-q["old"][k]["correct"] for k in ("train","holdout","audit")):
            raise ValueError("qualification gain mismatch")
    if seen!=expected: raise ValueError("missing trial")

def summarize(root,m):
    reports={}
    errors=[]
    for p in sorted(root.rglob("report.json")):
        try:
            r=json.loads(p.read_text())
            key=(r["edition"],r["seed"])
            if key in reports: raise ValueError("duplicate report")
            validate(r,m,p.parent)
            reports[key]=r
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(str(p)+": "+str(exc))
    missing=sorted({(e["id"],s) for e in m["editions"] for s in m["seeds"]}-set(reports))
    groups=[]
    for e in m["editions"]:
        for v in e["variants"]:
            rows=[row for r in reports.values() if r["edition"]==e["id"] for row in r["rows"] if row["variant"]==v]
            valid=[r for r in rows if r["status"]=="evaluated"]
            groups.append({"edition":e["id"],"variant":v,"trials":len(rows),"evaluated":len(valid),
                           "qualified":sum(r["qualification"]["no_regression"] for r in valid),
                           "migration":sum(r["migration_preserved"] for r in valid),
                           "final_state":sum(r["final_state_preserved"] for r in valid),
                           "before":sum(r["live_before"]["correct"] for r in rows),
                           "after":sum(r["live_after"]["correct"] for r in valid),
                           "total":sum(r["live_before"]["total"] for r in rows),
                           "distinct_sources":len({r["source"] for r in valid}),
                           "active_unchanged":sum(r["active_unchanged"] for r in rows)})
    return {"experiment":m["experiment"],"complete":not(missing or errors),"reports":len(reports),
            "missing":missing,"errors":errors,"groups":groups,
            "interpretation":"Predefined architecture templates; independent frozen roots, no activation or cumulative evolution. Live-state checks supplement finite historical qualification; they do not prove semantic equivalence."}

def markdown(s):
    lines=["# Genesis H: architecture and state preservation","",f"Reports: {s['reports']}; complete: {s['complete']}.","",
           "| Edition | Variant | Evaluated | Qualified | Migration | Final state | Live before | Live after | Distinct sources | Active unchanged |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in s["groups"]:
        n=r["trials"]
        lines.append(f"| {r['edition']} | {r['variant']} | {r['evaluated']}/{n} | {r['qualified']}/{n} | {r['migration']}/{n} | {r['final_state']}/{n} | {r['before']}/{r['total']} | {r['after']}/{r['total']} | {r['distinct_sources']} | {r['active_unchanged']}/{n} |")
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
