"""Reconcile completion and report exact independent audit counts."""
import json,sys
from pathlib import Path
M=json.loads(Path(__file__).with_name("manifest.json").read_text())
found={}
errors=[]
print("# Repaired machine endurance\n")
print("| Machine | Replicas | Before | Audit | Shift | Invalid records | Seconds |")
print("|---|---:|---:|---:|---:|---:|---:|")
for p in sorted(Path(sys.argv[1]).rglob("report.json")):
    d=json.loads(p.read_text());e=d["edition"]
    if e in found or d["commit"]!=M["snapshots"].get(e):
        errors.append("identity mismatch "+e);continue
    found[e]=d
    expected=M["seeds"][:M["limits"][e]]
    if d["status"]!="executed" or [r["seed"] for r in d["replicas"]]!=expected:
        errors.append("incomplete "+e)
    a=b=n=s=t=invalid=base_n=0
    for replica in d["replicas"]:
        for row in replica["records"]:
            before,after,shift=row.get("before"),row.get("after"),row.get("shift")
            if row.get("trial",{}).get("valid") is False or not after:
                invalid+=1;continue
            if before:
                a+=before["correct"];base_n+=before["total"]
            b+=after["correct"];n+=after["total"]
            if shift:s+=shift["correct"];t+=shift["total"]
    before=f"{a}/{base_n}" if base_n else "—"
    shifted=f"{s}/{t}" if t else "—"
    print(f"| {e} | {len(d['replicas'])}/{len(expected)} | {before} | {b}/{n} | {shifted} | {invalid} | {d.get('seconds',0):.1f} |")
missing=sorted(set(M["snapshots"])-set(found))
print("\nV1–V3 matched integer tasks. V4 distinct generated worlds; V5 supplied solver; V6–V7 predefined alternatives, not spontaneous learning. Original affine tests and V8 typed tests use different workloads. Do not rank unlike tasks. Invalid records excluded from audit denominators and counted separately.")
print(f"\nMissing: {missing}; errors: {errors}.")
sys.exit(bool(missing or errors))
