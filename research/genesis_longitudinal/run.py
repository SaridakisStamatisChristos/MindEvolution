"""Finite batch repetition with verified checkpoint reopen; never stage or approve."""
import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback
from protocol import manifest,digest,write_json,metrics

def experiment(runner,seed,out,m):
    from mindevolution.lab.controller import Laboratory,LabStore
    from mindevolution.lab.bank import demo_bank
    from mindevolution.lab.bootstrap import seed_genome
    root=seed_genome()
    bank=demo_bank()
    path=out/"lab.sqlite3"
    with LabStore(path) as store:
        lab=Laboratory(store,runner)
        initial=lab.initialize(bank,root)
        pinned=store.current().identity
    report={"baseline":initial,"root":root.digest,"parent_identity":pinned,"batches":[],"rows":[]}
    count=0
    for batch in m["batches"]:
        t0=time.monotonic()
        # A fresh connection for each batch verifies persistent ledger recovery.
        with LabStore(path) as store:
            lab=Laboratory(store,runner)
            if store.current().identity!=pinned or len(store.trials())!=count:
                raise AssertionError("checkpoint recovery mismatch")
            if store.bank().identity!=bank.identity:
                raise AssertionError("bank changed")
            prior=[{"id":t.id,**t.data()} for t in store.trials()]
            if prior!=report["rows"]:
                raise AssertionError("ledger changed")
            rows=list(lab.run(rounds=batch,seed=seed,calls=m["calls_per_batch"]))
            if len(rows)!=batch:
                raise RuntimeError("batch did not complete")
            report["rows"].extend(rows)
            count+=batch
            if store.current().identity!=pinned or store.current().genome!=root:
                raise AssertionError("active source/state changed")
            recovered=[{"id":t.id,**t.data()} for t in store.trials()]
            if recovered!=report["rows"]:
                raise AssertionError("ledger mismatch")
            status=lab.status()
            board=lab.leaderboard()
            report["batches"].append({"size":batch,"cumulative":count,"metrics":metrics(recovered),
                                      "status":status,"leaderboard":[r["id"] for r in board],
                                      "calls":rows[-1]["report"]["campaign_calls"],
                                      "seconds":round(time.monotonic()-t0,6),"parent_unchanged":True})
            # Record each unique source as inert JSON, never execute a descendant.
            for row in rows:
                if row["source"] is not None:
                    file=out/(row["source"]+"-source.json")
                    if not file.exists():
                        write_json(file,lab.inspect(row["id"])["files"])
        print("batch",batch,"cumulative",count,"metrics",report["batches"][-1]["metrics"],flush=True)
    return report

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
            "python":sys.version,"platform":platform.platform(),"status":"failed","runtime_image":None}
    try:
        from mindevolution.pyrewrite import DockerRunner
        runner=DockerRunner(timeout=m["timeout_seconds"])
        report["runtime_image"]=runner.image_identity()
        report.update(experiment(runner,a.seed,out,m))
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
