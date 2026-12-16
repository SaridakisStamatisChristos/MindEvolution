"""Observe produced hypotheses from repaired snapshots; fixed finite experiment."""
import argparse, hashlib, json, os, random, subprocess, sys, time
from itertools import count
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research"/"endurance"))
import run as endurance
M=json.loads((HERE/"manifest.json").read_text())

def original(snapshot,seed):
    m=endurance.load("original_machine",snapshot/"mind_evolution_repaired.py")
    rng=random.Random(seed)
    a,b=rng.randint(-16,16),rng.randint(-16,16)
    train=[(x,a*x+b) for x in range(-10,11)]
    audit=[(x,a*x+b) for x in range(-100,-75)]+[(x,a*x+b) for x in range(75,100)]
    exp=m.MindEvolutionExperiment(10,seed=seed,test_scenarios=train)
    exp.initialize_population()
    before,n=m.audit(exp.get_best_mind(),audit)
    trace=[]
    for _ in range(200):
        trace.append(exp.run_generation())
    best=exp.get_best_mind()
    after,_=m.audit(best,audit)
    return [{"task":"affine","target":[a,b],"before":{"correct":before,"total":n},
            "after":{"correct":after,"total":n},"winner":best.get_status_report(),
            "trace":trace[::10]+trace[-1:],"population":[x.get_status_report() for x in exp.population]}]

def symbolic(seed,out):
    from mindevolution.goals import Case,Goal,evaluate
    from mindevolution.program import Expr
    from mindevolution.search import synthesize
    rng=random.Random(seed)
    mode=seed%4
    a,b=rng.randint(-8,8),rng.randint(-8,8)
    width=2 if mode==3 else 1
    def oracle(x):
        if mode==0:return a*x[0]+b
        if mode==1:return x[0]*x[0]+a*x[0]+b
        if mode==2:return abs(x[0])+b
        return abs(x[0]-x[1])+b
    points=set()
    while len(points)<48: points.add(tuple(rng.randint(-40,40) for _ in range(width)))
    points=sorted(points);rng.shuffle(points)
    cases=tuple(Case(x,oracle(x)) for x in points)
    goal=Goal("explore",cases[:16],cases[16:32])
    base=Expr("c",value=0)
    # Search sees training only; holdout and independent audit are external.
    result=synthesize(goal.train,base,budget=5000,seed=seed)
    chosen=result.program
    return [{"task":str(mode),"target_parameters":[a,b],
             "before":evaluate(base,cases[32:]).data(),"after":evaluate(chosen,cases[32:]).data(),
             "holdout":evaluate(chosen,goal.holdout).data(),"program":chosen.data(),
             "evaluations":result.evaluations,"niches":result.niches}]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--edition",required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    e=a.edition
    snapshot=a.snapshot.resolve()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    actual=subprocess.check_output(["git","-C",str(snapshot),"rev-parse","HEAD"],text=True).strip()
    if actual!=M["snapshots"][e]: raise ValueError("snapshot mismatch")
    sys.path.insert(0,str(snapshot))
    os.chdir(snapshot)
    start=time.monotonic()
    report={"edition":e,"commit":actual,"status":"running","replicas":[]}
    endurance.save(out/"report.json",report)
    try:
        if e not in ("original","V1","V8"):
            pilot=endurance.load("fixed_pilot",ROOT/"research"/"genesis"/"pilot.py")
            from mindevolution.pyrewrite import DockerRunner
            runner=DockerRunner(timeout=15)
            report["runtime_image"]=runner.image_identity()
            fn={"V2":pilot.python_once,"V3":pilot.openended,"V4":pilot.ecosystem,
                "V5":pilot.programmable,"V6":pilot.wholeapp,"V7":pilot.laboratory}[e]
        cap=M["trial_caps"][e]
        for i in (count() if cap is None else range(cap)):
            if time.monotonic()-start>=M["soft_seconds"]: break
            seed=M["seed_start"]+M["seed_stride"]*i
            t=time.monotonic()
            dest=out/str(seed);dest.mkdir()
            rows=original(snapshot,seed) if e=="original" else symbolic(seed,dest) if e=="V1" else endurance.typed(seed) if e=="V8" else fn(seed,dest,runner)
            endurance.save(dest/"observations.json",rows)
            report["replicas"].append({"seed":seed,"seconds":time.monotonic()-t,"records":len(rows)})
            if i % 100 == 0:
                endurance.save(out/"report.json",report)
                print(e,seed,"records",len(rows),flush=True)
        report["status"]="executed" if len(report["replicas"])==M["trial_caps"][e] else "time_budget"
    except Exception as exc:
        report["status"]="failed";report["error"]=str(exc);raise
    finally:
        report["seconds"]=time.monotonic()-start
        endurance.save(out/"report.json",report)

if __name__=="__main__":main()
