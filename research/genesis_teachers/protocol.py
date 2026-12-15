"""Fixed-root, one-step experiments; no candidate becomes a later parent."""
import hashlib
import json
from pathlib import Path

def manifest():
    return json.loads(Path(__file__).with_name("manifest.json").read_text())

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

def seed_for(seed,namespace,key):
    return int(digest([seed,namespace,key])[:16],16)

def write_json(path,x):
    path=Path(path)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(path)

def shape(x):
    # JSON tree size/depth; not algorithmic complexity or semantic novelty.
    children=list(x.values()) if type(x) is dict else x if type(x) is list else []
    s=[shape(v) for v in children]
    return (1+sum(a for a,b in s),1+max((b for a,b in s),default=0))

def complexity(world):
    return {"schema_nodes":shape(world["schema"])[0],"schema_depth":shape(world["schema"])[1],
            "rule_nodes":shape(world["rule"])[0],"rule_depth":shape(world["rule"])[1]}

def score(expected,observed):
    if len(expected)!=len(observed):
        raise ValueError("answer count mismatch")
    mismatches=[{"index":i,"expected":e,"observed":a} for i,(e,a) in enumerate(zip(expected,observed)) if canonical(e)!=canonical(a)]
    return {"correct":len(expected)-len(mismatches),"total":len(expected),"mismatches":mismatches}

def majority(train):
    from collections import Counter
    counts=Counter(canonical(y) for _,y in train)
    return json.loads(min(counts,key=lambda k:(-counts[k],k)))

def reward(parent_holdout,selected_holdout,external,valid,n):
    # V4's exact credit formula with a single frozen parent.
    return (max(0,selected_holdout-parent_holdout)+int(external==n and parent_holdout<n)) if valid else 0
