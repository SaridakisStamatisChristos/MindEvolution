"""Frozen, paired structural scaling workloads."""
import hashlib
import json
import random
from pathlib import Path

def manifest():
    return json.loads(Path(__file__).with_name("manifest.json").read_text())

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

def write_json(path,x):
    path=Path(path)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(path)

def lit(x): return ["literal",x]

def bank(seed,m):
    """Same latent examples across levels of each axis; no audit overlap."""
    result=[]
    n=m["samples_per_split"]*3
    for axis,levels in m["axes"].items():
        rng=random.Random(int(digest([seed,axis])[:16],16))
        scalars=rng.sample(range(-100,101),n)
        # Unique first coordinate guarantees distinct prefixes at each width.
        vectors=[[x]+[rng.randint(-100,100) for _ in range(max(levels)-1)] for x in scalars]
        for level in levels:
            if axis=="depth":
                schema=["int",-100,100]
                rule=["input"]
                for _ in range(level):
                    schema=["record",{"payload":schema}]
                    rule=["get",rule,lit("payload")]
                rule=["add",rule,lit(1)]
                inputs=[]
                for x in scalars:
                    value=x
                    for _ in range(level): value={"payload":value}
                    inputs.append(value)
                answers=[x+1 for x in scalars]
            elif axis=="width":
                schema=["array",["int",-100,100],level,level]
                rule=["sum",["input"]]
                inputs=[v[:level] for v in vectors]
                answers=[sum(v) for v in inputs]
            elif axis=="composition":
                schema=["int",-100,100]
                rule=["list",*[["add",["input"],lit(i+1)] for i in range(level)]]
                inputs=scalars
                answers=[[x+i+1 for i in range(level)] for x in inputs]
            else:
                raise ValueError("unknown axis")
            rows=list(zip(inputs,answers))
            k=m["samples_per_split"]
            cases={key:[[x,y] for x,y in part] for key,part in
                   zip(("train","holdout","audit"),(rows[:k],rows[k:2*k],rows[2*k:]))}
            world={"schema":schema,"rule":rule}
            result.append({"axis":axis,"level":level,"world":world,"cases":cases,
                           "workload":digest([world,cases])})
    return result

def score(expected,observed):
    if len(expected)!=len(observed): raise ValueError("wrong result count")
    return {"correct":sum(canonical(x)==canonical(y) for x,y in zip(expected,observed)),
            "total":len(expected),"observed":list(observed)}

def majority(rows):
    from collections import Counter
    counts=Counter(canonical(y) for _,y in rows)
    return json.loads(min(counts,key=lambda k:(-counts[k],k)))
