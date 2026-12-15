"""Finite independent tests of the frozen V4 solver, without transfer or activation."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback
from protocol import manifest,digest,write_json,bank,score,majority,canonical

def trial(runner,root,spec,m,seed,out):
    from mindevolution.ecosystem.evaluation import Meter,evaluate
    from mindevolution.ecosystem.laws import evaluate as oracle,LawError
    from mindevolution.pyrewrite.runner import RunError
    errors=(RunError,LawError,ValueError,TypeError)
    cases=spec["cases"]
    for rows in cases.values():
        for x,y in rows:
            if canonical(oracle(spec["rule"],x))!=canonical(y):
                raise AssertionError("independent oracle mismatch")
    tr,ho=(tuple(tuple(v) for v in cases[k]) for k in ("train","holdout"))
    meter=Meter(runner,m["calls_per_trial"])
    row={**spec,"status":"invalid_solver","root":root.digest,"candidates":[]}
    def assess(genome,split):
        rows=cases[split]
        try:
            observed=[json.loads(x) for x in meter.predict(genome,tuple(tuple(v) for v in rows))]
            return score([y for _,y in rows],observed)
        except errors as exc:
            return {"correct":None,"total":len(rows),"invalid":True,"reason":str(exc)[:240]}
    row["control"]={k:score([y for _,y in cases[k]],[majority(tr)]*len(cases[k])) for k in ("audit","shift")}
    try:
        old=evaluate(meter,root,tr,ho)
        row["before"]={k:assess(root,k) for k in ("audit","shift")}
        best=old
        proposals=()
        try:
            proposals=meter.propose(root,tr,seed=int(digest([seed,spec["task"]])[:16],16),
                                    budget=m["search_budget"],limit=m["proposal_limit"])
        except errors as exc:
            row["rewrite_error"]=str(exc)[:240]
        for g in proposals:
            try:
                e=evaluate(meter,g,tr,ho)
                ok=all(not a or b for a,b in zip(old.holdout_mask,e.holdout_mask))
                improves=ok and e.key[:4]>best.key[:4]
                row["candidates"].append({"source":g.digest,"score":e.data(),"no_regression":ok,
                                          "selected_at_evaluation":improves})
                if improves: best=e
            except errors as exc:
                row["candidates"].append({"source":g.digest,"invalid":True,"reason":str(exc)[:240]})
        row["after"]={k:assess(best.genome,k) for k in ("audit","shift")}
        row.update(status="evaluated",selected=best.genome.digest,selected_holdout=best.holdout_correct,
                   source_bytes=best.genome.byte_size)
        write_json(out/(spec["task"]+"-sources.json"),
                   {"parent":root.data(),"proposals":[g.data() for g in proposals],"selected":best.genome.digest})
    except errors as exc:
        row["reason"]=str(exc)[:240]
    row["calls"]=meter.used
    return row

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    m=manifest()
    if a.seed not in m["seeds"]: p.error("unregistered seed")
    snapshot=a.snapshot.resolve()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    sha=subprocess.check_output(["git","-C",str(snapshot),"rev-parse","HEAD"],text=True).strip()
    if sha!=m["snapshot"]: raise RuntimeError("snapshot mismatch")
    sys.path.insert(0,str(snapshot))
    os.chdir(snapshot)
    start=time.monotonic()
    report={"experiment":m["experiment"],"manifest":digest(m),"commit":sha,"seed":a.seed,
            "python":sys.version,"platform":platform.platform(),"status":"failed","runtime_image":None,"rows":[]}
    try:
        from mindevolution.pyrewrite import DockerRunner
        from mindevolution.ecosystem.bootstrap import solver
        runner=DockerRunner(timeout=m["timeout_seconds"])
        report["runtime_image"]=runner.image_identity()
        root=solver("compact")
        report["root"]=root.digest
        for spec in bank(a.seed,m):
            t=time.monotonic()
            row=trial(runner,root,spec,m,a.seed,out)
            row["seconds"]=round(time.monotonic()-t,6)
            report["rows"].append(row)
            write_json(out/"report.json",report)
            print(row["task"],row["status"],row.get("after",{}).get("audit",{}).get("correct"),
                  row.get("after",{}).get("shift",{}).get("correct"),flush=True)
        report["status"]="executed"
    except Exception as exc:
        report["error"]=str(exc)[:400]
        traceback.print_exc()
    finally:
        report["seconds"]=round(time.monotonic()-start,6)
        write_json(out/"report.json",report)
    return 0 if report["status"]=="executed" else 1

if __name__=="__main__":
    raise SystemExit(main())
