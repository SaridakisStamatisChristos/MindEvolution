"""Independent single-trial evaluation, not recursive evolution or activation."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback

from workloads import manifest, digest, write_json, make_workloads, measure, control

class CountedRunner:
    def __init__(self,runner):
        self.runner=runner
        self.calls=0
    def image_identity(self):
        return self.runner.image_identity()
    def solve(self,*args,**kwargs):
        self.calls+=1
        return self.runner.solve(*args,**kwargs)
    def rewrite(self,*args,**kwargs):
        self.calls+=1
        return self.runner.rewrite(*args,**kwargs)

def goal_from_data(name,data):
    from mindevolution.goals import Goal,Case
    def cases(split):
        return tuple(Case(tuple(x),y) for x,y in data[split])
    return Goal(name,cases("train"),cases("holdout"))

def module_changes(old,new):
    a,b=old.data(),new.data()
    return sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))

def assess(solve,data,errors):
    result={}
    for split in ("audit","shift"):
        try:
            rows=data[split]
            xs=tuple(tuple(x) for x,_ in rows)
            a=tuple(solve(xs))
            b=tuple(reversed(solve(tuple(reversed(xs)))))
            if a!=b:
                raise ValueError("order-dependent predictions")
            result[split]=measure(rows,a)
        except errors as exc:
            result[split]={"correct":None,"total":len(data[split]),"invalid":True,"reason":str(exc)[:160]}
    return result

def symbolic(name,data,seed,out,spec):
    from mindevolution.agent import Agent
    from mindevolution.store import Store
    goal=goal_from_data(name,data)
    with Store(out/(name+".sqlite3")) as store:
        store.register(goal)
        root=store.current(name)[1]
        baseline=assess(lambda xs:[root.run(x) for x in xs],data,(ValueError,))
        result=Agent(store).evolve(name,budget=spec["search_budget"],seed=seed)
        winner=store.current(name)[1]
        return {"baseline":baseline,"selected":assess(lambda xs:[winner.run(x) for x in xs],data,(ValueError,)),
                "accepted":result["accepted"],"evaluations":result["evaluations"],"calls":0,
                "parent":root.digest,"source":winner.digest,"nodes":winner.size,"program":winner.data()}

def source_trial(edition,name,data,seed,out,spec,runner):
    from mindevolution.pyrewrite.engine import PythonAgent,Registry
    from mindevolution.pyrewrite.runner import RunError
    if edition=="V2":
        from mindevolution.pyrewrite.seed import seed_genome
        root=seed_genome()
    else:
        from mindevolution.openended.bootstrap import bootstrap
        root=bootstrap()
    goal=goal_from_data(name,data)
    errors=(RunError,ValueError,TypeError,RecursionError)
    start_calls=runner.calls
    with Registry(":memory:") as store:
        agent=PythonAgent(store,runner)
        old=agent._evaluate(root,goal)
        base=assess(lambda xs:runner.solve(root,xs),data,errors)
        context={"files":root.data(),"goal":"current-task","train":goal.data()["train"],
                 "revision":0,"train_score":old.data()["train"],
                 "search_budget":spec["search_budget"],"seed":seed}
        proposals=()
        records=[]
        winner=root
        best=old
        try:
            proposals=runner.rewrite(root,context)
        except errors as exc:
            records.append({"status":"rewrite_failed","reason":str(exc)[:160]})
        seen={root.digest}
        for g in proposals[:spec["proposal_limit"]]:
            if g.digest in seen:
                records.append({"source":g.digest,"status":"duplicate"})
                continue
            seen.add(g.digest)
            try:
                q=agent._evaluate(g,goal)
                valid=q.improves(old)
                records.append({"source":g.digest,"status":"qualified" if valid else "no_gain_or_regression",
                                "score":q.data(),"changed_modules":module_changes(root,g)})
                if valid and q.key>best.key:
                    winner,best=g,q
            except errors as exc:
                records.append({"source":g.digest,"status":"invalid","reason":str(exc)[:160]})
        # Selection is finished before independent audit and shifted scoring.
        # No candidate is installed, activated, or supplied as a later parent.
        write_json(out/(name+"-sources.json"),{"parent":root.data(),"proposals":[g.data() for g in proposals],
                                               "selected_digest":winner.digest})
        selected=assess(lambda xs:runner.solve(winner,xs),data,errors)
        return {"baseline":base,"selected":selected,"accepted":winner!=root,"calls":runner.calls-start_calls,
                "parent":root.digest,"source":winner.digest,"source_bytes":winner.byte_size,
                "candidates":records,"changed_modules":module_changes(root,winner)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--edition",required=True)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    m=manifest()
    edition=next((x for x in m["editions"] if x["id"]==a.edition),None)
    if edition is None or a.seed not in m["seeds"]:
        p.error("unregistered experiment")
    path=a.snapshot.resolve()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    sha=subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()
    if sha!=edition["sha"]:
        raise RuntimeError("snapshot mismatch")
    sys.path.insert(0,str(path))
    os.chdir(path)
    start=time.monotonic()
    report={"experiment":m["experiment"],"manifest":digest(m),"edition":a.edition,"seed":a.seed,
            "commit":sha,"python":sys.version,"platform":platform.platform(),"runtime_image":None,
            "status":"failed","rows":[]}
    try:
        runner=None
        if a.edition!="V1":
            from mindevolution.pyrewrite import DockerRunner
            runner=CountedRunner(DockerRunner(timeout=m["timeout_seconds"]))
            report["runtime_image"]=runner.image_identity()
        bank=make_workloads(a.seed)
        write_json(out/"workloads.json",bank)
        for name,data in bank.items():
            t=time.monotonic()
            result=symbolic(name,data,a.seed,out,m) if runner is None else source_trial(a.edition,name,data,a.seed,out,m,runner)
            report["rows"].append({"task":name,"workload":digest(data),"control":control(data),
                                   "seconds":round(time.monotonic()-t,6),**result})
            # Preserve partial evidence if the next task fails.
            write_json(out/"report.json",report)
            print(name, result["selected"]["audit"]["correct"],result["selected"]["shift"]["correct"],flush=True)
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
