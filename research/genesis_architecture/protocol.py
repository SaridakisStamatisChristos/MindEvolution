"""Frozen stateful task specifications and independent live-state checks."""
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

def put(key,value): return {"op":"put","key":key,"value":value}
def get(key): return {"op":"get","key":key}
def compute(values): return {"op":"compute","values":values}

def reference(events,items,operation):
    f={"len":len,"max":max,"min":min,"sum":sum}[operation]
    state=dict(items)
    outputs=[]
    for event in events:
        if event["op"]=="put":
            state[event["key"]]=event["value"]
            outputs.append(True)
        elif event["op"]=="get":
            outputs.append(state.get(event["key"]))
        elif event["op"]=="compute":
            outputs.append(f(event["values"]))
        else:
            raise ValueError("unexpected event")
    return outputs,state

def specification(seed,operation):
    rng=random.Random(seed)
    tag=str(seed)
    value={"numbers":[rng.randint(-90,90),0,True,None],"record":{"tag":tag,"flag":False}}
    def numbers(n):
        return [rng.randint(-300,300) for _ in range(n)]
    def episode(events,initial=None):
        expected,_=reference(events,initial or {},operation)
        record={"events":events,"expected":expected}
        if initial is not None: record["state"]={"items":initial}
        return record
    suite={
        "train":[episode([put("training",tag),get("training"),compute([-5,2,9]),compute([4,-7,11,3])])],
        "holdout":[episode([put("held",value),get("held"),compute(numbers(5)),get("missing")])],
        "audit":[episode([get("legacy"),compute(numbers(7)),put("legacy",False),get("legacy")],
                         {"legacy":value}),
                 episode([put("overwritten",1),put("overwritten",True),get("overwritten"),compute(numbers(9))])]
    }
    live=[get("persist"),get("absent"),compute(numbers(12)),put("persist",{"changed":value}),
          get("persist"),put("new",[]),get("new")]
    expected,final=reference(live,{"persist":value},operation)
    return {"suite":suite,"seed_value":value,"live_events":live,"live_expected":expected,"final_records":final}

def scores(expected,observed):
    if len(expected)!=len(observed): raise ValueError("output count mismatch")
    return {"correct":sum(canonical(a)==canonical(b) for a,b in zip(expected,observed)),
            "total":len(expected),"observed":observed}

def changes(old,new):
    return {"changed":sorted(k for k in set(old)&set(new) if old[k]!=new[k]),
            "added":sorted(set(new)-set(old)),"removed":sorted(set(old)-set(new))}

def records(state):
    if type(state) is not dict:
        return None
    if "records" in state: return state["records"]
    return state.get("items")
