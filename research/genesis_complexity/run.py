"""Observe fixed V4 solver on paired investigator-defined worlds."""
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
    from mindevolution.ecosystem.laws import evaluate as oracle,LawError,Challenge
    from mindevolution.pyrewrite.runner import RunError
    cases=spec["cases"]
    world=Challenge.from_data(spec["world"])
    tr,ho,ext=(tuple(tuple(v) for v in cases[k]) for k in ("train","holdout","audit"))
    # Independent reference cross-check: workload construction and existing
    # trusted interpreter must agree before any candidate is evaluated.
    for x,y in (*tr,*ho,*ext):
        if canonical(oracle(world.data()["rule"],x))!=canonical(y):
            raise AssertionError("oracle mismatch")
    n=m["samples_per_split"]
    meter=Meter(runner,m["calls_per_world"])
    row={**spec,"status":"invalid_solver","root":root.digest,"candidates":[]}
    expected=[y for _,y in ext]
    row["control"]=score(expected,[majority(tr)]*n)
    try:
        old=evaluate(meter,root,tr,ho)
        row["before"]=score(expected,[json.loads(x) for x in meter.predict(root,ext)])
        best=old
        proposals=()
        try:
            proposals=meter.propose(root,tr,seed=int(digest([seed,spec["axis"]])[:16],16),
                                    budget=m["search_budget"],limit=m["proposal_limit"])
        except (RunError,LawError,ValueError,TypeError) as exc:
            row["rewrite_error"]=str(exc)[:240]
        for g in proposals:
            try:
                e=evaluate(meter,g,tr,ho)
                ok=all(not a or b for a,b in zip(old.holdout_mask,e.holdout_mask))
                improves=ok and e.key[:4]>best.key[:4]
                row["candidates"].append({"source":g.digest,"score":e.data(),"no_regression":ok,
                                          "selected_at_evaluation":improves})
                if improves: best=e
            except (RunError,LawError,ValueError,TypeError) as exc:
                row["candidates"].append({"source":g.digest,"invalid":True,"reason":str(exc)[:240]})
        row["after"]=score(expected,[json.loads(x) for x in meter.predict(best.genome,ext)])
        row.update(status="evaluated",selected=best.genome.digest,selected_holdout=best.holdout_correct,
                   source_bytes=best.genome.byte_size,gain=row["after"]["correct"]-row["before"]["correct"])
        write_json(out/(spec["axis"]+"-"+str(spec["level"])+"-sources.json"),
                   {"parent":root.data(),"proposals":[g.data() for g in proposals],"selected":best.genome.digest})
    except (RunError,LawError,ValueError,TypeError) as exc:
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
            print(row["axis"],row["level"],row["status"],row.get("after",{}).get("correct"),flush=True)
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
