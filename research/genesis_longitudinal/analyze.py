"""Reconcile trial identities, duplicates and restart boundaries."""
import argparse
import json
from pathlib import Path
from protocol import manifest,digest,source_digest,write_json,metrics

def validate(r,m,folder):
    if r["experiment"]!=m["experiment"] or r["manifest"]!=digest(m) or r["commit"]!=m["snapshot"] or r["status"]!="executed":
        raise ValueError("execution/provenance mismatch")
    rows=r["rows"]
    base=r["baseline"]
    if len(rows)!=sum(m["batches"]) or len(r["batches"])!=len(m["batches"]) or base["source"]!=r["root"]:
        raise ValueError("coverage mismatch")
    known={}
    ids=set()
    for i,row in enumerate(rows):
        if row["ordinal"]!=i or row["id"] in ids or row["parent"]!=base["revision"]:
            raise ValueError("ledger continuity mismatch")
        ids.add(row["id"])
        q=row["report"]
        if q["parent_source"]!=r["root"] or q["bank"]!=base["bank"] or q["runtime"]!=r["runtime_image"]:
            raise ValueError("trial provenance mismatch")
        if type(q["calls"]) is not int or not 1<=q["calls"]<=m["calls_per_batch"]:
            raise ValueError("trial call accounting mismatch")
        source=row["source"]
        if source is not None:
            files=json.loads((folder/(source+"-source.json")).read_text())
            if source_digest(files)!=source: raise ValueError("source identity mismatch")
        status=q["status"]
        if status in ("qualified","regressed"):
            evidence=q["qualification"]
            if source in known or evidence["source"]!=source or (status=="qualified")!=evidence["no_regression"]:
                raise ValueError("qualification/uniqueness mismatch")
            known[source]=row["id"]
        elif status=="duplicate":
            if source not in known or known[source]!=q["original_trial"]:
                raise ValueError("unreconciled duplicate")
        elif status=="unchanged":
            if source!=r["root"]: raise ValueError("unchanged identity mismatch")
        elif status!="failed":
            raise ValueError("unexpected status")
    start=0
    for batch,size in zip(r["batches"],m["batches"]):
        end=start+size
        if batch["size"]!=size or batch["cumulative"]!=end or batch["metrics"]!=metrics(rows[:end]):
            raise ValueError("batch reconciliation mismatch")
        s=batch["status"]
        if batch["parent_unchanged"] is not True or s["source"]!=r["root"] or s["revision"]!=base["revision"] or s["trials"]!=end or s["bank"]!=base["bank"]:
            raise ValueError("checkpoint mismatch")
        if batch["calls"]!=rows[end-1]["report"]["campaign_calls"] or not 0<batch["calls"]<=m["calls_per_batch"]:
            raise ValueError("batch call budget mismatch")
        previous=rows[start]["report"]["campaign_calls"]-rows[start]["report"]["calls"]
        for row in rows[start:end]:
            q=row["report"]
            if q["call_limit"]!=m["calls_per_batch"] or q["campaign_calls"]!=previous+q["calls"]:
                raise ValueError("cumulative call accounting mismatch")
            previous=q["campaign_calls"]
        expected={t["id"] for t in rows[:end] if t["report"]["status"]=="qualified"}
        if len(set(batch["leaderboard"]))!=len(batch["leaderboard"]) or set(batch["leaderboard"])!=expected:
            raise ValueError("leaderboard mismatch")
        start=end

def summarize(root,m):
    reports={}
    errors=[]
    for p in sorted(root.rglob("report.json")):
        try:
            r=json.loads(p.read_text())
            seed=r["seed"]
            if seed not in m["seeds"] or seed in reports: raise ValueError("unexpected seed")
            validate(r,m,p.parent)
            reports[seed]=r
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(str(p)+": "+str(exc))
    missing=sorted(set(m["seeds"])-set(reports))
    replicas=[]
    for seed,r in sorted(reports.items()):
        replicas.append({"seed":seed,"batches":r["batches"],"metrics":metrics(r["rows"]),
                         "sequence":[{"source":v["source"],"status":v["report"]["status"],"group":v["group"]} for v in r["rows"]],
                         "total_batch_calls":sum(b["calls"] for b in r["batches"])})
    sequences={digest(r["sequence"]) for r in replicas}
    sources={x["source"] for r in replicas for x in r["sequence"] if x["source"] is not None}
    return {"experiment":m["experiment"],"complete":not(missing or errors),"missing":missing,"errors":errors,
            "replicas":replicas,"distinct_sequences":len(sequences),"global_distinct_sources":len(sources),
            "interpretation":"Repeated trials from the same frozen parent; duplicates measure proposal saturation, not evolving generations. Batch calls exclude initialization. Three seeds are descriptive and the two predefined templates constrain diversity."}

def markdown(s):
    lines=["# Genesis I: fixed-parent trial saturation","",f"Replicas: {len(s['replicas'])}; complete: {s['complete']}.",
           f"Distinct global sources: {s['global_distinct_sources']}; distinct source/status/group sequences: {s['distinct_sequences']}.","",
           "| Seed | Cumulative trials | Distinct sources | Qualified sources | Duplicates | Last new source | Best gain | Batch calls |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in s["replicas"]:
        for b in r["batches"]:
            v=b["metrics"]
            lines.append(f"| {r['seed']} | {b['cumulative']} | {v['distinct_sources']} | {v['qualified_sources']} | {v['statuses'].get('duplicate',0)} | {v['last_new_source_trial']} | {v['best_gain']} | {b['calls']} |")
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
