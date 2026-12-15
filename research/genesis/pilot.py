"""Fixed, finite pilot on exact historical snapshots. Generated code is data.

Python sources proposed by the engines only execute via their inherited isolated
runner. This driver does not activate or feed unreviewed candidates back into
a proposal parent. The symbolic DSL uses its existing trusted interpreter.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
import time
import traceback

MANIFEST=Path(__file__).with_name("manifest.json")
def load_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))

def identity(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def write_json(path,value):
    path=Path(path)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(path)

def common_tasks(seed):
    from mindevolution.goals import Goal,Case
    rng=random.Random(seed)
    definitions=(("affine",1,lambda x:2*x[0]+1),
                 ("distance",2,lambda x:abs(x[0]-x[1])),
                 ("quadratic",1,lambda x:x[0]*x[0]+x[0]))
    result=[]
    for name,width,oracle in definitions:
        points=set()
        while len(points)<48:
            points.add(tuple(rng.randint(-40,40) for _ in range(width)))
        values=sorted(points)
        rng.shuffle(values)
        cases=tuple(Case(x,oracle(x)) for x in values)
        result.append((Goal(name,cases[:16],cases[16:32]),cases[32:]))
    return tuple(result)

def case_data(cases):
    return [[list(c.inputs),c.expected] for c in cases]

def integer_audit(runner,genome,cases):
    xs=tuple(c.inputs for c in cases)
    first=runner.solve(genome,xs)
    second=tuple(reversed(runner.solve(genome,tuple(reversed(xs)))))
    if first!=second or len(first)!=len(xs):
        raise ValueError("invalid or unstable candidate outputs")
    return {"correct":sum(x==c.expected for x,c in zip(first,cases)),
            "total":len(xs),"absolute_error":sum(abs(x-c.expected) for x,c in zip(first,cases))}

def score(c,t):
    return {"correct":c,"total":t}

def record_common(goal,external,before,after,**extra):
    return {"task":goal.name,"workload":identity({"goal":goal.data(),"audit":case_data(external)}),
            "before":before,"after":after,**extra}

def symbolic(seed,out,runner):
    from mindevolution.agent import Agent
    from mindevolution.goals import evaluate
    from mindevolution.store import Store
    rows=[]
    for goal,external in common_tasks(seed):
        with Store(out/(goal.name+".sqlite3")) as store:
            store.register(goal)
            old=store.current(goal.name)[1]
            result=Agent(store).evolve(goal.name,budget=5000,seed=seed)
            new=store.current(goal.name)[1]
            rows.append(record_common(goal,external,evaluate(old,external).data(),evaluate(new,external).data(),
                        accepted=result["accepted"],evaluations=result["evaluations"],program=new.data(),
                        baseline=old.digest,source=new.digest))
    return rows

def python_once(seed,out,runner):
    from mindevolution.pyrewrite.engine import PythonAgent,Registry
    from mindevolution.pyrewrite.seed import seed_genome
    from mindevolution.pyrewrite.runner import RunError
    rows=[]
    for goal,external in common_tasks(seed):
        root=seed_genome()
        with Registry(":memory:") as reg:
            agent=PythonAgent(reg,runner)
            baseline=agent._evaluate(root,goal)
            before=integer_audit(runner,root,external)
            context={"files":root.data(),"goal":"current-task","train":goal.data()["train"],
                     "revision":0,"train_score":baseline.data()["train"],"search_budget":5000,"seed":seed}
            best=root
            best_score=baseline
            candidates=[]
            try:
                proposals=runner.rewrite(root,context)
            except RunError as exc:
                proposals=()
                candidates.append({"status":"rewrite_failed","reason":str(exc)[:160]})
            for g in proposals:
                try:
                    q=agent._evaluate(g,goal)
                    valid=q.improves(baseline)
                    candidates.append({"source":g.digest,"qualified":valid,"score":q.data()})
                    if valid and q.key>best_score.key:
                        best,best_score=g,q
                except (RunError,ValueError) as exc:
                    candidates.append({"source":g.digest,"status":"invalid","reason":str(exc)[:160]})
            after=integer_audit(runner,best,external)
            # Archive the exact proposed sources as inert JSON. Never activate.
            write_json(out/(goal.name+"-proposals.json"),[g.data() for g in proposals])
            rows.append(record_common(goal,external,before,after,baseline=root.digest,source=best.digest,
                        accepted=best!=root,candidates=candidates,source_bytes=best.byte_size))
    return rows

def openended(seed,out,runner):
    from mindevolution.openended.bootstrap import bootstrap
    from mindevolution.openended.curriculum import Task
    from mindevolution.openended.meta import learning_trial
    rows=[]
    for goal,external in common_tasks(seed):
        family="polynomial" if goal.name=="quadratic" else goal.name
        task=Task(family,1,seed,goal,external)
        root=bootstrap()
        result=learning_trial(runner,root,task,budget=5000,seed=seed,limit=4)
        rows.append(record_common(goal,external,score(result["before"],result["total"]),
                    score(result["after"],result["total"]),baseline=root.digest,trial=result))
    return rows

def ecosystem(seed,out,runner):
    from mindevolution.ecosystem.bootstrap import initial_worlds,solver,teacher
    from mindevolution.ecosystem.teachers import Teacher,invent
    from mindevolution.ecosystem.evaluation import Meter,adapt
    from mindevolution.ecosystem.campaign import splits
    from mindevolution.ecosystem.laws import LawError
    meter=Meter(runner,64)
    worlds=initial_worlds()
    origin=teacher("recombine")
    invented,children,rejected=invent(meter,Teacher(origin),worlds,seed=seed,limit=2)
    root=solver()
    write_json(out/"teacher-proposals.json",[t.genome.data() for t in children])
    rows=[]
    for w in (worlds[0],worlds[1],*invented):
        try:
            tr,ho,ext=splits(w,seed,4)
        except LawError as exc:
            rows.append({"task":w.id,"world":w.data(),"status":"invalid_world","reason":str(exc)[:160]})
            continue
        result=adapt(meter,root,tr,ho,ext,seed=seed,budget=2000,limit=1)
        rows.append({"task":w.id,"world":w.data(),"workload":identity([tr,ho,ext]),
                     "generated":w in invented,"before":score(result["before"],result["total"]),
                     "after":score(result["after"],result["total"]),"trial":result})
    write_json(out/"teacher-summary.json",{"teacher":origin.digest,"descendants":[t.genome.digest for t in children],
                "rejected":rejected,"generated":[w.id for w in invented],"calls":meter.used,"limit":meter.limit})
    return rows

def programmable(seed,out,runner):
    from mindevolution.programmable import ApprovedWorld,build_suite,assess
    from mindevolution.pyrewrite import Genome
    world=ApprovedWorld.from_data(json.loads(Path("examples/programmable-world.json").read_text()))
    root=Genome.from_data({"agent.py":"def solve(x): return None\ndef rewrite(context): return []\n"})
    reference=Genome.from_data(json.loads(Path("examples/programmable-solver.json").read_text()))
    suite=build_suite(runner,world,seed=seed,count=8)
    before=assess(runner,root,suite)
    after=assess(runner,reference,suite)
    return [{"task":"provided-reference-solver","workload":suite.identity,"before":before["audit"],
             "after":after["audit"],"baseline":before,"provided":after,"learned":False}]

def wholeapp(seed,out,runner):
    from mindevolution.wholeapp.bootstrap import demo_suite,seed_genome
    from mindevolution.wholeapp.controller import Application,Store
    suite=demo_suite()
    with Store(out/"application.sqlite3") as store:
        app=Application(store,runner)
        old=app.initialize(suite,seed_genome())
        result=app.propose()
        if result.get("status")=="awaiting_operator_approval":
            write_json(out/"proposal.json",app.inspect(result["proposal"]))
        current=app.status()
        if current["source"]!=old["source"]:
            raise AssertionError("unapproved activation")
        return [{"task":"predefined-architecture-change","workload":suite.identity,
                 "before":old["score"]["audit"],"after":result.get("new",{}).get("audit",old["score"]["audit"]),
                 "proposal":result,"active_unchanged":True,"predefined":True}]

def laboratory(seed,out,runner):
    from mindevolution.lab.bank import demo_bank
    from mindevolution.lab.bootstrap import seed_genome
    from mindevolution.lab.controller import Laboratory,LabStore
    with LabStore(out/"lab.sqlite3") as store:
        lab=Laboratory(store,runner)
        baseline=lab.initialize(demo_bank(),seed_genome())
        trials=list(lab.run(rounds=2,seed=seed,calls=120))
        if lab.status()["source"]!=baseline["source"]:
            raise AssertionError("unapproved activation")
        for t in trials:
            write_json(out/("trial-"+str(t["id"])+".json"),lab.inspect(t["id"]))
        return [{"task":"architecture-trial-"+str(t["ordinal"]),"workload":baseline["bank"],
                 "before":baseline["score"]["audit"],
                 "after":t["report"].get("qualification",{}).get("new",{}).get("audit"),
                 "trial":t,"active_unchanged":True,"predefined":True} for t in trials]

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--edition",required=True)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args(argv)
    manifest=load_manifest()
    spec=next((x for x in manifest["editions"] if x["id"]==a.edition),None)
    if spec is None or a.seed not in manifest["seeds"]:
        p.error("only preregistered edition and seed allowed")
    snapshot=a.snapshot.resolve()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    actual=subprocess.check_output(["git","-C",str(snapshot),"rev-parse","HEAD"],text=True).strip()
    if actual!=spec["sha"]:
        raise RuntimeError("snapshot SHA mismatch")
    sys.path.insert(0,str(snapshot))
    os.chdir(snapshot)
    start=time.monotonic()
    report={"schema":1,"experiment":manifest["experiment"],"edition":a.edition,"seed":a.seed,
            "commit":actual,"manifest":identity(manifest),"python":sys.version,"platform":platform.platform(),
            "scope":spec["scope"],"runtime_image":None,"status":"failed","records":[]}
    try:
        runner=None
        if a.edition!="V1":
            from mindevolution.pyrewrite import DockerRunner
            runner=DockerRunner(timeout=15)
            report["runtime_image"]=runner.image_identity()
        dispatch={"V1":symbolic,"V2":python_once,"V3":openended,"V4":ecosystem,
                  "V5":programmable,"V6":wholeapp,"V7":laboratory}
        report["records"]=dispatch[a.edition](a.seed,out,runner)
        report["status"]="executed"
    except Exception as exc:
        report["error"]=str(exc)[:400]
        traceback.print_exc()
    finally:
        report["seconds"]=round(time.monotonic()-start,6)
        write_json(out/"report.json",report)
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"]=="executed" else 1

if __name__=="__main__":
    raise SystemExit(main())
