"""Observe frozen V4 teachers and solver in isolated single-step trials."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback
from protocol import manifest,canonical,digest,seed_for,write_json,complexity,score,majority,reward

def experiment(runner,seed,out,m):
    from mindevolution.ecosystem.bootstrap import initial_worlds,solver,teacher
    from mindevolution.ecosystem.teachers import Teacher,invent
    from mindevolution.ecosystem.evaluation import Meter,evaluate
    from mindevolution.ecosystem.campaign import splits,structural_novelty
    from mindevolution.ecosystem.laws import LawError
    from mindevolution.pyrewrite.runner import RunError
    root=solver("compact")
    worlds=initial_worlds()
    if len(worlds)!=m["initial_world_count"]:
        raise ValueError("initial world count changed")
    bank={w.id:w for w in worlds}
    origins={w.id:["initial"] for w in worlds}
    teachers=[]
    for mode in m["modes"]:
        t=teacher(mode)
        meter=Meter(runner,1)
        rec={"mode":mode,"source":t.digest,"proposed":[],"offspring":[],"rejected":0,"status":"ok"}
        try:
            created,children,rejected=invent(meter,Teacher(t),worlds,seed=seed_for(seed,"teacher",mode),
                                              limit=m["worlds_per_teacher"])
            rec["proposed"]=[w.id for w in created]
            rec["rejected"]=rejected
            rec["offspring"]=[c.genome.digest for c in children]
            # Archive proposed teacher source only; never execute descendants.
            write_json(out/(mode+"-teacher-sources.json"),[c.genome.data() for c in children])
            for w in created:
                bank.setdefault(w.id,w)
                origins.setdefault(w.id,[]).append(mode)
        except (RunError,LawError,ValueError,TypeError) as exc:
            rec.update(status="failed",reason=str(exc)[:240])
        rec["calls"]=meter.used
        teachers.append(rec)
    rows=[]
    for wid,w in bank.items():
        n=m["samples_per_split"]
        row={"world_id":wid,"world":w.data(),"origins":sorted(set(origins[wid])),
             "category":"initial" if "initial" in origins[wid] else "generated",
             "complexity":complexity(w.data()),"structural_novelty":structural_novelty(w,worlds),
             "status":"invalid_world"}
        meter=Meter(runner,m["calls_per_world"])
        try:
            tr,ho,ext=splits(w,seed_for(seed,"cases",wid),n)
            data={"train":tr,"holdout":ho,"audit":ext}
            row["workload"]=digest(data)
            row["cases"]=data
        except (LawError,ValueError,TypeError) as exc:
            row["reason"]=str(exc)[:240]
            row["calls"]=0
            rows.append(row)
            continue
        row["status"]="invalid_solver"
        row["candidates"]=[]
        try:
            old=evaluate(meter,root,tr,ho)
            expected=[y for _,y in ext]
            before=score(expected,[json.loads(x) for x in meter.predict(root,ext)])
            best=old
            candidates=()
            try:
                candidates=meter.propose(root,tr,seed=seed_for(seed,"solver",wid),
                                         budget=m["search_budget"],limit=m["proposal_limit"])
            except (RunError,LawError,ValueError,TypeError) as exc:
                row["rewrite_error"]=str(exc)[:240]
            for g in candidates:
                try:
                    e=evaluate(meter,g,tr,ho)
                    ok=all(not a or b for a,b in zip(old.holdout_mask,e.holdout_mask))
                    improves=ok and e.key[:4]>best.key[:4]
                    row["candidates"].append({"source":g.digest,"score":e.data(),"no_regression":ok,
                                              "selected_at_evaluation":improves})
                    if improves:
                        best=e
                except (RunError,LawError,ValueError,TypeError) as exc:
                    row["candidates"].append({"source":g.digest,"invalid":True,"reason":str(exc)[:240]})
            after=score(expected,[json.loads(x) for x in meter.predict(best.genome,ext)])
            baseline=score(expected,[majority(tr)]*n)
            row.update(status="evaluated",before=before,after=after,control=baseline,
                       root=root.digest,selected=best.genome.digest,selected_holdout=best.holdout_correct,
                       parent_holdout=old.holdout_correct,credit=reward(old.holdout_correct,best.holdout_correct,after["correct"],True,n),
                       gain=after["correct"]-before["correct"])
            write_json(out/(wid+"-solver-sources.json"),{"parent":root.data(),"proposals":[g.data() for g in candidates],
                                                        "selected":best.genome.digest})
        except (RunError,LawError,ValueError,TypeError) as exc:
            row["reason"]=str(exc)[:240]
        row["calls"]=meter.used
        rows.append(row)
        print(row["category"],wid[:10],row["status"],row.get("gain"),flush=True)
    return {"teachers":teachers,"worlds":rows,"root":root.digest}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    m=manifest()
    if a.seed not in m["seeds"]:
        p.error("unregistered seed")
    snapshot=a.snapshot.resolve()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    sha=subprocess.check_output(["git","-C",str(snapshot),"rev-parse","HEAD"],text=True).strip()
    if sha!=m["snapshot"]:
        raise RuntimeError("snapshot mismatch")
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
