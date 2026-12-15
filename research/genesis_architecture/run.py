"""Evaluate architecture proposals and state migration without activating source."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback
from protocol import manifest,digest,write_json,specification,scores,changes,records,canonical,put

def trial(edition,seed,task,root,variants,runner,out):
    from mindevolution.wholeapp.contracts import Suite,stable_episode
    from mindevolution.wholeapp.controller import Application,Store
    from mindevolution.pyrewrite.runner import RunError
    spec=specification(seed,task)
    suite=Suite.from_data(spec["suite"])
    rows=[]
    with Store(out/(task+".sqlite3")) as store:
        app=Application(store,runner)
        initial=app.initialize(suite,root)
        app.act(put("persist",spec["seed_value"]))
        rev=store.current()
        pinned=rev.identity
        base=stable_episode(runner,root,{"mode":"live","state":rev.state,"events":spec["live_events"]})
        for v in variants:
            row={"task":task,"variant":v,"workload":digest(spec),"root":root.digest,
                 "baseline":initial["score"],"live_before":scores(spec["live_expected"],base["outputs"]),
                 "status":"invalid"}
            try:
                context={"files":root.data(),"state":rev.state,"train":spec["suite"]["train"]}
                if edition=="V7":
                    context["research"]={"seed":seed,"trial":v,"group":"controlled"}
                g=runner.app_propose(root,context)
                if g.digest==root.digest:
                    row.update(status="unchanged",source=g.digest)
                else:
                    q=app._qualification(rev,suite,g)
                    result=stable_episode(runner,g,{"mode":"live","state":q["migrated_state"],"events":spec["live_events"]})
                    delta=changes(root.data(),g.data())
                    if any(q[k]!=value for k,value in delta.items()):
                        raise AssertionError("source diff mismatch")
                    row.update(status="evaluated",source=g.digest,qualification=q,**delta,
                               live_after=scores(spec["live_expected"],result["outputs"]),
                               final_state=result["state"],
                               migration_preserved=canonical(records(q["migrated_state"]))==canonical({"persist":spec["seed_value"]}),
                               final_state_preserved=canonical(records(result["state"]))==canonical(spec["final_records"]))
                    # The exact source is archived only as inert data. No
                    # candidate is staged, approved or used as a proposal parent.
                    write_json(out/(task+"-"+str(v)+"-source.json"),{"parent":root.data(),"candidate":g.data(),
                                                                      "source":g.digest})
            except (RunError,ValueError,TypeError) as exc:
                row["reason"]=str(exc)[:240]
            if store.current().identity!=pinned or store.current().id!=rev.id:
                raise AssertionError("active source or state changed")
            row["active_unchanged"]=True
            rows.append(row)
            print(task,v,row["status"],row.get("live_after",{}).get("correct"),flush=True)
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--edition",required=True)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    m=manifest()
    edition=next((x for x in m["editions"] if x["id"]==a.edition),None)
    if edition is None or a.seed not in m["seeds"]: p.error("unregistered experiment")
    path=a.snapshot.resolve()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    sha=subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()
    if sha!=edition["sha"]: raise RuntimeError("snapshot mismatch")
    sys.path.insert(0,str(path))
    os.chdir(path)
    start=time.monotonic()
    report={"experiment":m["experiment"],"manifest":digest(m),"commit":sha,"edition":a.edition,"seed":a.seed,
            "python":sys.version,"platform":platform.platform(),"status":"failed","runtime_image":None,"rows":[]}
    try:
        from mindevolution.pyrewrite import DockerRunner
        if a.edition=="V6":
            from mindevolution.wholeapp.bootstrap import seed_genome
        else:
            from mindevolution.lab.bootstrap import seed_genome
        runner=DockerRunner(timeout=m["timeout_seconds"])
        report["runtime_image"]=runner.image_identity()
        root=seed_genome()
        report["root"]=root.digest
        for task in m["tasks"]:
            report["rows"].extend(trial(a.edition,a.seed,task,root,edition["variants"],runner,out))
            write_json(out/"report.json",report)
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
