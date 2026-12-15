"""Frozen, deterministic integer workloads with disjoint interpolation/extrapolation."""
from __future__ import annotations
import hashlib
import json
import random
from pathlib import Path

def manifest():
    return json.loads(Path(__file__).with_name("manifest.json").read_text())

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def write_json(path,value):
    path=Path(path)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+"\n")
    tmp.replace(path)

def make_workloads(seed):
    definitions={
        "affine":(1,lambda x:3*x[0]-7),
        "cubic":(1,lambda x:x[0]**3-x[0]),
        "distance":(2,lambda x:abs(x[0]-x[1])+3),
        "piecewise":(1,lambda x:2*x[0]+3 if x[0]<0 else -x[0]+5),
        "predicate":(2,lambda x:int((x[0]<-2)!=(x[1]<3))),
        "quadratic":(1,lambda x:2*x[0]**2-3*x[0]+1),
    }
    result={}
    for name in sorted(definitions):
        width,oracle=definitions[name]
        rng=random.Random(int(digest([seed,name])[:16],16))
        points=set()
        while len(points)<48:
            points.add(tuple(rng.randint(-40,40) for _ in range(width)))
        ordinary=sorted(points)
        rng.shuffle(ordinary)
        shifted=set()
        while len(shifted)<16:
            shifted.add(tuple(rng.choice((-1,1))*rng.randint(101,300) for _ in range(width)))
        # Require both signs among the shifted first coordinates.
        if len({x[0]>0 for x in shifted})<2:
            point=min(shifted)
            shifted.remove(point)
            shifted.add((-point[0],*point[1:]))
        def rows(xs):
            return [[list(x),oracle(x)] for x in xs]
        result[name]={"train":rows(ordinary[:16]),"holdout":rows(ordinary[16:32]),
                      "audit":rows(ordinary[32:]),"shift":rows(sorted(shifted))}
    return result

def nearest(train,x):
    return min(train,key=lambda row:(sum(abs(a-b) for a,b in zip(row[0],x)),row[0]))[1]

def measure(rows,predicted):
    if len(predicted)!=len(rows) or any(type(x) is not int for x in predicted):
        raise ValueError("invalid predictions")
    errors=[abs(y-actual) for (_,y),actual in zip(rows,predicted)]
    return {"correct":sum(e==0 for e in errors),"total":len(rows),"absolute_error":sum(errors),
            "mismatches":[{"input":x,"expected":y,"observed":a} for (x,y),a in zip(rows,predicted) if y!=a]}

def control(data):
    return {s:measure(data[s],[nearest(data["train"],x) for x,_ in data[s]]) for s in ("audit","shift")}
