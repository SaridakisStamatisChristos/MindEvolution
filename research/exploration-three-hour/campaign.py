"""Three-hour research campaign. Fixed interpreters; no executable source activation."""
import argparse
from collections import defaultdict, deque
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/"research"/"endurance"))
import run as endurance
M=json.loads((HERE/"manifest.json").read_text())

def python_once(seed,out,runner):
    from pilot import common_tasks, integer_audit, record_common, write_json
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
            # Keep proposals even if external evaluation rejects the winner.
            write_json(out/(goal.name+"-proposals.json"),[g.data() for g in proposals])
            try:
                after=integer_audit(runner,best,external)
            except (RunError,ValueError) as exc:
                candidates.append({"source":best.digest,"status":"audit_failed","reason":str(exc)[:160]})
                # This failure counts as an invalid audit, not a successful fallback.
                after={"correct":0,"total":len(external),"invalid":len(external)}

            rows.append(record_common(goal,external,before,after,baseline=root.digest,source=best.digest,
                        accepted=best!=root and not after.get("invalid"),candidates=candidates,source_bytes=best.byte_size))
    return rows



def original(m,seed,phase,archive):
    rng=random.Random(seed)
    bound=(4,10,16)[phase]
    a,b=rng.randint(-bound,bound),rng.randint(-bound,bound)
    train=[(x,a*x+b) for x in range(-10,11)]
    audit=[(x,a*x+b) for x in range(-100,-75)]+[(x,a*x+b) for x in range(75,100)]
    def evolve(warm):
        exp=m.MindEvolutionExperiment(10,seed=seed,test_scenarios=train)
        exp.initialize_population()
        if warm:
            for mind,program in zip(exp.population,archive):
                mind.capabilities["numeric_prediction"].implementation=program
                mind.evaluate_fitness(train)
        before,n=m.audit(exp.get_best_mind(),audit)
        trace=[]
        for i in range(200):
            state=exp.run_generation()
            if i%20==0 or i==199: trace.append(state)
        winner=exp.get_best_mind()
        after,_=m.audit(winner,audit)
        return winner,{"before":{"correct":before,"total":n},
            "after":{"correct":after,"total":n},"trace":trace}
    cold,base=evolve(False)
    warm,result=evolve(True)
    if warm.program in archive: archive.remove(warm.program)
    archive.appendleft(warm.program)
    return [{"task":"affine","target":[a,b],"phase":phase,
             "before":result["before"],"after":result["after"],"cold":base["after"],
             "program":warm.get_status_report()["program"],"cold_program":cold.get_status_report()["program"],
             "training_trace":result["trace"],"cold_trace":base["trace"],"archive_size":len(archive)}]

def symbolic(seed,phase,archive):
    from mindevolution.goals import Case,Goal,evaluate
    from mindevolution.program import Expr
    from mindevolution.search import synthesize
    rng=random.Random(seed)
    mode=seed%4
    bound=(4,8,16)[phase]
    a,b=rng.randint(-bound,bound),rng.randint(-bound,bound)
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
    goal=Goal("transfer",cases[:16],cases[16:32])
    base=Expr("c",value=0)
    cold=synthesize(goal.train,base,budget=5000,seed=seed)
    bank=archive[mode]
    warm=synthesize(goal.train,base,budget=5000,seed=seed,library=tuple(bank))
    chosen=warm.program
    hold=evaluate(chosen,goal.holdout)
    if hold.correct==len(goal.holdout) and warm.score.correct==len(goal.train):
        if chosen in bank: bank.remove(chosen)
        bank.appendleft(chosen)
    return [{"task":str(mode),"target_parameters":[a,b],"phase":phase,
             "before":evaluate(base,cases[32:]).data(),"after":evaluate(chosen,cases[32:]).data(),
             "cold":evaluate(cold.program,cases[32:]).data(),"holdout":hold.data(),
             "program":chosen.data(),"cold_program":cold.program.data(),
             "evaluations":warm.evaluations,"cold_evaluations":cold.evaluations,"archive_size":len(bank)}]

def typed(seed,phase,archive,build):
    from mindevolution.v8 import synthesize,assess
    rows=[]
    for spec in build(seed):
        c=spec["cases"]
        result=synthesize(c["train"],c["holdout"])
        fresh=result.program
        bank=archive[spec["task"]]
        # Only current training/holdout select the data-only hypothesis.
        def rank(expr):
            tr,ho=assess(expr,c["train"]),assess(expr,c["holdout"])
            return (-ho["correct"],ho["invalid"],-tr["correct"],expr.cost,expr.digest)
        selected=min((fresh,*bank),key=rank)
        train=assess(selected,c["train"]);hold=assess(selected,c["holdout"])
        if train["correct"]==train["total"] and hold["correct"]==hold["total"]:
            if selected in bank: bank.remove(selected)
            bank.appendleft(selected)
        rows.append({"task":spec["task"],"group":spec["group"],"phase":phase,"after":assess(selected,c["audit"]),
                     "cold":assess(fresh,c["audit"]),"shift":assess(selected,c["shift"]),
                     "cold_shift":assess(fresh,c["shift"]),"program":selected.data(),
                     "cold_program":fresh.data(),"reused":selected!=fresh,
                     "details":result.data(),"archive_size":len(bank)})
    return rows

def run_loop(edition, seconds, out, execute, seed_start, seed_stride, recoverable=()):
    start=time.monotonic()
    report={"edition":edition,"status":"running","seconds":0,"attempts":0,"completed":0,"errors":0}
    consecutive=0
    with (out/"observations.jsonl").open("x",encoding="utf-8") as log:
        try:
            while time.monotonic()-start<seconds:
                i=report["attempts"]
                seed=seed_start+seed_stride*i
                elapsed=time.monotonic()-start
                phase=min(2,int(3*elapsed/seconds))
                dest=out/str(seed)
                try:
                    rows=execute(seed,phase,dest)
                    event={"seed":seed,"phase":phase,"elapsed":elapsed,"rows":rows}
                    report["completed"]+=1
                    consecutive=0
                except recoverable as exc:
                    event={"seed":seed,"phase":phase,"elapsed":elapsed,"error":str(exc)[:400]}
                    report["errors"]+=1;consecutive+=1
                report["attempts"]+=1
                log.write(json.dumps(event,separators=(",",":"),allow_nan=False)+"\n")
                log.flush()
                if i%100==0 or "error" in event:
                    report["seconds"]=time.monotonic()-start
                    endurance.save(out/"report.json",report)
                    print(edition,"attempts",report["attempts"],"errors",report["errors"],flush=True)
                if consecutive>=20: raise RuntimeError("20 consecutive candidate/runner failures")
            report["status"]="time_budget"
        except BaseException as exc:
            report["status"]="failed";report["fatal"]=str(exc)[:400];raise
        finally:
            report["seconds"]=time.monotonic()-start
            endurance.save(out/"report.json",report)
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--edition",choices=tuple(M["snapshots"]),required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    e=a.edition; snapshot=a.snapshot.resolve();out=a.output.resolve()
    actual=subprocess.check_output(["git","-C",str(snapshot),"rev-parse","HEAD"],text=True).strip()
    if actual!=M["snapshots"][e]: raise ValueError("snapshot mismatch")
    out.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(snapshot));os.chdir(snapshot)
    endurance.save(out/"identity.json",{"edition":e,"commit":actual,"seconds":M["soft_seconds"]})
    recoverable=()
    if e=="original":
        m=endurance.load("original_machine",snapshot/"mind_evolution_repaired.py")
        archive=deque(maxlen=5)
        execute=lambda seed,phase,dest:original(m,seed,phase,archive)
    elif e=="V1":
        archive=defaultdict(lambda:deque(maxlen=32))
        execute=lambda seed,phase,dest:symbolic(seed,phase,archive)
    elif e=="V8":
        import mindevolution.v8  # Bind the frozen snapshot before workload imports.
        sys.path.insert(1,str(ROOT/"research"/"v8_qualification"))
        from workloads import build
        archive=defaultdict(lambda:deque(maxlen=8))
        execute=lambda seed,phase,dest:typed(seed,phase,archive,build)
    else:
        sys.path.insert(1,str(ROOT/"research"/"genesis"))
        import pilot
        from mindevolution.pyrewrite import DockerRunner
        from mindevolution.pyrewrite.runner import RunError
        runner=DockerRunner(timeout=15)
        endurance.save(out/"runtime.json",{"image":runner.image_identity()})
        recoverable=(RunError,)
        fn={"V2":python_once,"V3":pilot.openended,"V4":pilot.ecosystem,
            "V5":pilot.programmable,"V6":pilot.wholeapp,"V7":pilot.laboratory}[e]
        def execute(seed,phase,dest):
            dest.mkdir()
            return fn(seed,dest,runner)
    run_loop(e,M["soft_seconds"],out,execute,M["seed_start"],M["seed_stride"],recoverable)

if __name__=="__main__":main()
