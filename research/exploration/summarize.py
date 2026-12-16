"""Audit completion, score counts, and distinct produced hypotheses."""
import hashlib,json,sys
from pathlib import Path
M=json.loads(Path(__file__).with_name("manifest.json").read_text())
def key(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
found=set();errors=[]
print("# One-hour exploration\n")
print("| Machine | Replicas / cap | Audit | Shift | Distinct observed hypotheses | Invalid | Seconds |")
print("|---|---:|---:|---:|---:|---:|---:|")
for p in sorted(Path(sys.argv[1]).rglob("report.json")):
    d=json.loads(p.read_text());e=d["edition"]
    if e in found or d["commit"]!=M["snapshots"].get(e):
        errors.append("identity mismatch "+e);continue
    found.add(e);cap=M["trial_caps"][e]
    expected=[M["seed_start"]+M["seed_stride"]*i for i in range(len(d["replicas"]))]
    if d["status"] not in ("executed","time_budget") or [r["seed"] for r in d["replicas"]]!=expected or (cap is not None and (len(expected)>cap or (d["status"]=="executed" and len(expected)!=cap))) or (cap is None and (d["status"]!="time_budget" or d["seconds"]<M["soft_seconds"])):
        errors.append("incomplete "+e)
    acc=n=shift=sn=invalid=0;hyp=set()
    for rep in d["replicas"]:
        dest=p.parent/str(rep["seed"])
        rows=json.loads((dest/"observations.json").read_text())
        if len(rows)!=rep["records"]:errors.append("record count "+e)
        for row in rows:
            a=row.get("after");s=row.get("shift")
            if row.get("trial",{}).get("valid") is False or not a:invalid+=1;continue
            acc+=a["correct"];n+=a["total"]
            if s:shift+=s["correct"];sn+=s["total"]
            if e=="original":hyp.add(key(row["winner"]["program"]))
            elif e=="V1":hyp.add(key(row["program"]))
            elif e=="V2":hyp.update(c["source"] for c in row.get("candidates",[]) if "source" in c)
            elif e=="V4" and row.get("generated"):hyp.add(key(row["world"]))
            elif e=="V6" and (dest/"proposal.json").exists():hyp.add(key(json.loads((dest/"proposal.json").read_text()).get("files",{})))
            elif e=="V7" and row.get("trial",{}).get("source"):hyp.add(row["trial"]["source"])
            elif e=="V8":hyp.add(key(row["details"]["program"]))
    count=str(len(hyp)) if e not in ("V3","V5") else "not measured"
    print(f"| {e} | {len(expected)}/{cap if cap is not None else 'time'} | {acc}/{n} | {shift}/{sn} | {count} | {invalid} | {d.get('seconds',0):.1f} |")
missing=sorted(set(M["snapshots"])-found)
print("\nDistinct encodings are not proven semantic novelty. V4 counts generated worlds; V2 counts candidate digests; other measured editions count selected programs or architecture proposals. V5 uses a supplied reference and V6/V7 predefined proposals. Fixed-root independent source trials, no autonomous recursive self-improvement. Workloads differ; scores are descriptive. Inspect artifacts for exact outputs and traces.")
print(f"\nMissing: {missing}; errors: {errors}.")
sys.exit(bool(missing or errors))
