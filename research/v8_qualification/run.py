"""Finite matched evaluation of fixed DSL and historical frozen baselines."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback
from workloads import manifest,scope,canonical,digest,write_json,measure,control

class CountedRunner:
    def __init__(self,r): self.r,self.calls=r,0
    def image_identity(self): return self.r.image_identity()
    def solve(self,*args): self.calls+=1; return self.r.solve(*args)
    def rewrite(self,*args): self.calls+=1; return self.r.rewrite(*args)
    def json_solve(self,*args): self.calls+=1; return self.r.json_solve(*args)

def v8(spec,engine,m):
    from mindevolution.v8 import Config,synthesize,assess
    cfg=Config(budget=m["budget"],max_path=1 if engine=="flat" else 8,composition=engine!="no_comp")
    c=spec["cases"]
    result=synthesize(c["train"],c["holdout"],cfg)
    return {"selected":{k:assess(result.program,c[k]) for k in ("audit","shift")},
            "details":result.data(),"calls":0}

def integer_goal(spec):
    from mindevolution.goals import Goal,Case
    c=spec["cases"]
    return Goal("current-task",tuple(Case(tuple(x),y) for x,y in c["train"]),
                tuple(Case(tuple(x),y) for x,y in c["holdout"]))

def predict(runner,genome,rows,kind):
    from mindevolution.pyrewrite.runner import RunError
    try:
        xs=tuple(tuple(x) if kind=="solve" else x for x,_ in rows)
        fn=getattr(runner,kind)
        a=tuple(fn(genome,xs))
        b=tuple(reversed(fn(genome,tuple(reversed(xs)))))
        if len(a)!=len(xs) or canonical(a)!=canonical(b):
            raise ValueError("unstable or incomplete outputs")
        return measure(rows,[{"observed":v} for v in a])
    except (RunError,ValueError,TypeError) as exc:
        return measure(rows,[{"invalid":True,"reason":str(exc)[:160]} for _ in rows])

def v1(spec,seed,m,out):
    from mindevolution.store import Store
    from mindevolution.agent import Agent
    goal=integer_goal(spec)
    with Store(out/(spec["task"]+".sqlite3")) as store:
        store.register(goal)
        result=Agent(store).evolve(goal.name,budget=m["budget"],seed=seed)
        winner=store.current(goal.name)[1]
        scores={k:measure(spec["cases"][k],[{"observed":winner.run(tuple(x))} for x,_ in spec["cases"][k]]) for k in ("audit","shift")}
        return {"selected":scores,"details":{"program":winner.data(),"source":winner.digest,
                "evaluations":result["evaluations"],"accepted":result["accepted"],"nodes":winner.size},"calls":0}

def v3(spec,seed,m,runner,out):
    from mindevolution.openended.bootstrap import bootstrap
    from mindevolution.pyrewrite.engine import PythonAgent,Registry
    from mindevolution.pyrewrite.runner import RunError
    goal=integer_goal(spec)
    root=bootstrap()
    begin=runner.calls
    proposals=()
    failures=[]
    best=root
    with Registry(":memory:") as reg:
        agent=PythonAgent(reg,runner)
        old=agent._evaluate(root,goal)
        quality=old
        context={"files":root.data(),"goal":"current-task","train":goal.data()["train"],
                 "revision":0,"train_score":old.data()["train"],"search_budget":m["budget"],"seed":seed}
        try:
            proposals=runner.rewrite(root,context)
        except (RunError,ValueError) as exc:
            failures.append(str(exc)[:160])
        for g in proposals[:4]:
            try:
                q=agent._evaluate(g,goal)
                if q.improves(old) and q.key>quality.key: best,quality=g,q
            except (RunError,ValueError) as exc: failures.append(str(exc)[:160])
        scores={k:predict(runner,best,spec["cases"][k],"solve") for k in ("audit","shift")}
        write_json(out/(spec["task"]+"-sources.json"),{"parent":root.data(),"proposals":[g.data() for g in proposals],"selected":best.digest})
        return {"selected":scores,"details":{"source":best.digest,"score":quality.data(),"errors":failures},"calls":runner.calls-begin}

def v4(spec,seed,m,runner,out):
    from mindevolution.ecosystem.bootstrap import solver
    from mindevolution.ecosystem.evaluation import Meter,evaluate
    from mindevolution.ecosystem.laws import LawError
    from mindevolution.pyrewrite.runner import RunError
    root=solver("compact")
    begin=runner.calls
    meter=Meter(runner,15)
    tr,ho=(tuple(tuple(v) for v in spec["cases"][k]) for k in ("train","holdout"))
    old=evaluate(meter,root,tr,ho)
    best=old
    proposals=()
    failures=[]
    try: proposals=meter.propose(root,tr,seed=seed,budget=m["budget"],limit=m["proposal_limit"])
    except (RunError,LawError,ValueError) as exc: failures.append(str(exc)[:160])
    for g in proposals:
        try:
            e=evaluate(meter,g,tr,ho)
            if e.key[:4]>best.key[:4] and all(not a or b for a,b in zip(old.holdout_mask,e.holdout_mask)): best=e
        except (RunError,LawError,ValueError) as exc: failures.append(str(exc)[:160])
    scores={k:predict(runner,best.genome,spec["cases"][k],"json_solve") for k in ("audit","shift")}
    write_json(out/(spec["task"]+"-sources.json"),{"parent":root.data(),"proposals":[g.data() for g in proposals],"selected":best.genome.digest})
    return {"selected":scores,"details":{"source":best.genome.digest,"score":best.data(),"errors":failures},"calls":runner.calls-begin}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine",required=True)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--candidate-sha",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    m=manifest()
    if a.engine not in m["engines"] or a.seed not in m["seeds"]: p.error("unregistered job")
    path=a.snapshot.resolve()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    sha=subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()
    if sha!=m["engines"][a.engine].get("sha",a.candidate_sha): raise RuntimeError("snapshot mismatch")
    sys.path.insert(0,str(path))
    os.chdir(path)
    report={"experiment":m["experiment"],"manifest":digest(m),"engine":a.engine,"seed":a.seed,"commit":sha,
            "candidate_sha":a.candidate_sha,"python":sys.version,"platform":platform.platform(),"runtime_image":None,
            "status":"failed","rows":[]}
    start=time.monotonic()
    try:
        runner=None
        if a.engine in ("V3","V4"):
            from mindevolution.pyrewrite import DockerRunner
            runner=CountedRunner(DockerRunner(timeout=m["timeout"]))
            report["runtime_image"]=runner.image_identity()
        tasks=scope(a.seed,a.engine,m)
        write_json(out/"workloads.json",tasks)
        for t in tasks:
            begin=time.monotonic()
            if a.engine=="V1": result=v1(t,a.seed,m,out)
            elif a.engine=="V3": result=v3(t,a.seed,m,runner,out)
            elif a.engine=="V4": result=v4(t,a.seed,m,runner,out)
            else: result=v8(t,a.engine,m)
            kinds=["majority","zero"]+(["nearest"] if t["group"]=="arithmetic" else [])
            row={"task":t["task"],"group":t["group"],"workload":t["workload"],"preserved":t["preserved"],
                 "controls":{k:{s:control(t,s,k) for s in ("audit","shift")} for k in kinds},
                 "seconds":round(time.monotonic()-begin,6),**result}
            report["rows"].append(row)
            write_json(out/"report.json",report)
            print(t["task"],row["selected"]["audit"]["correct"],row["selected"]["shift"]["correct"],flush=True)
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
