"""Run existing bounded experiments on frozen repaired machines."""
import argparse, importlib.util, json, os, sys, time, subprocess
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
M=json.loads((HERE/"manifest.json").read_text())

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    return module

def save(path,data):
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+"\n")
    temp.replace(path)

def original(snapshot,seed):
    m=load("original_machine",snapshot/"mind_evolution_repaired.py")
    rows=[]
    for a,b in [(3,7),(-3,7),(5,-9),(-7,-3),(0,11),(12,12)]:
        train=[(x,a*x+b) for x in range(-10,11)]
        audit=[(x,a*x+b) for x in list(range(-100,-75))+list(range(75,100))]
        exp=m.MindEvolutionExperiment(10,seed=seed,test_scenarios=train)
        exp.initialize_population()
        before,n=m.audit(exp.get_best_mind(),audit)
        trace=[]
        for _ in range(100):
            trace.append(exp.run_generation()["best_fitness"])
        after,n2=m.audit(exp.get_best_mind(),audit)
        assert n==n2 and all(x<=y for x,y in zip(trace,trace[1:]))
        rows.append({"task":f"affine_{a}_{b}","before":{"correct":before,"total":n},
            "after":{"correct":after,"total":n},"winner":exp.get_best_mind().get_status_report(),
            "fitness_trace":trace})
    return rows

def typed(seed):
    from mindevolution.v8 import synthesize,assess
    sys.path.insert(1,str(ROOT/"research"/"v8_qualification"))
    from workloads import build
    rows=[]
    for spec in build(seed):
        c=spec["cases"]
        result=synthesize(c["train"],c["holdout"])
        a=assess(result.program,c["audit"])
        b=assess(result.program,c["shift"])
        rows.append({"task":spec["task"],"group":spec["group"],"after":a,
            "shift":b,"details":result.data()})
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--edition",required=True)
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    e=args.edition
    snapshot=args.snapshot.resolve()
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    assert e in M["snapshots"]
    actual=subprocess.check_output(["git","-C",str(snapshot),"rev-parse","HEAD"],text=True).strip()
    if actual!=M["snapshots"][e]: raise ValueError("snapshot mismatch")
    sys.path.insert(0,str(snapshot))
    os.chdir(snapshot)
    start=time.monotonic()
    report={"edition":e,"commit":actual,"status":"running","replicas":[]}
    save(out/"report.json",report)
    try:
        if e not in ("original","V8"):
            pilot=load("fixed_pilot",ROOT/"research"/"genesis"/"pilot.py")
            runner=None
            if e!="V1":
                from mindevolution.pyrewrite import DockerRunner
                runner=DockerRunner(timeout=15)
                report["runtime_image"]=runner.image_identity()
            fn={"V1":pilot.symbolic,"V2":pilot.python_once,"V3":pilot.openended,
                "V4":pilot.ecosystem,"V5":pilot.programmable,"V6":pilot.wholeapp,"V7":pilot.laboratory}[e]
        for seed in M["seeds"][:M["limits"][e]]:
            started=time.monotonic()
            dest=out/str(seed)
            dest.mkdir()
            rows=original(snapshot,seed) if e=="original" else typed(seed) if e=="V8" else fn(seed,dest,runner)
            report["replicas"].append({"seed":seed,"seconds":time.monotonic()-started,"records":rows})
            save(out/"report.json",report)
            print(e,seed,"records",len(rows),flush=True)
        report["status"]="executed"
    except Exception as exc:
        report["status"]="failed"
        report["error"]=str(exc)
        raise
    finally:
        report["seconds"]=time.monotonic()-start
        save(out/"report.json",report)
if __name__=="__main__": main()
