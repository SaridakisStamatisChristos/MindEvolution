"""Fixed cross-domain tasks and distribution shifts, with independent references."""
import hashlib
import json
import random
from collections import Counter,deque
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

def graph(rng,n,dag):
    return {"edges":[[j for j in range(n) if (j>i if dag else j!=i) and rng.randrange(4)==0] for i in range(n)],
            "start":rng.randrange(n),"goal":rng.randrange(n)}

def ref_path(g):
    # Enumerate reachable vertices by BFS, using lexicographic neighbor order.
    seen={g["start"]}
    todo=deque([[g["start"]]])
    while todo:
        path=todo.popleft()
        if path[-1]==g["goal"]: return path
        for v in sorted(set(g["edges"][path[-1]])):
            if v not in seen:
                seen.add(v)
                todo.append(path+[v])
    return []

def ref_game(g):
    # Recursive winning-state oracle independent of the historical solver.
    from functools import lru_cache
    @lru_cache(None)
    def winning(i):
        return any(not winning(j) for j in g["edges"][i])
    return min((j for j in g["edges"][g["start"]] if not winning(j)),default=-1)

def definitions():
    x=["input"]
    item=["var","item"]
    def arr(rng,shift):
        return [rng.randint(-300 if shift else -20,300 if shift else 20)
                for _ in range(rng.randint(10,16) if shift else rng.randint(3,6))]
    def text(rng,shift):
        return "".join(rng.choice("XYZ012" if shift else "abcdef")
                       for _ in range(rng.randint(12,18) if shift else rng.randint(4,8)))
    def record(rng,shift):
        limit=300 if shift else 20
        return {"a":rng.randint(-limit,limit),"b":rng.randint(-limit,limit)}
    def wrapped(rng,shift):
        return {"payload":{"values":arr(rng,shift)}}
    return {
        "array_reverse":("array","length-and-magnitude",["reverse",x],arr,lambda a:a[::-1]),
        "array_squares":("array","length-and-magnitude",["map",x,["mul",item,item]],arr,lambda a:[v*v for v in a]),
        "graph_game":("game","graph-size",["game",x],lambda r,s:graph(r,16 if s else 8,True),ref_game),
        "graph_path":("graph","graph-size",["path",x],lambda r,s:graph(r,16 if s else 8,False),ref_path),
        "positive_filter":("array","length-and-magnitude",["filter",x,["lt",lit(0),item]],arr,lambda a:[v for v in a if v>0]),
        "record_sum":("record","numeric-magnitude",["add",["get",x,lit("a")],["get",x,lit("b")]],record,lambda a:a["a"]+a["b"]),
        "text_reverse":("text","alphabet-and-length",["reverse",x],text,lambda a:a[::-1]),
        "wrapped_sum":("nested-record","length-and-magnitude",["sum",["get",["get",x,lit("payload")],lit("values")]],wrapped,lambda a:sum(a["payload"]["values"]))
    }

def bank(seed,m):
    result=[]
    n=m["samples_per_split"]
    for name in m["tasks"]:
        domain,shift,rule,sample,reference=definitions()[name]
        seen=set()
        cases={}
        for split in ("train","holdout","audit","shift"):
            rng=random.Random(int(digest([seed,name,split])[:16],16))
            rows=[]
            for _ in range(1000):
                a=sample(rng,split=="shift")
                key=canonical(a)
                if key in seen: continue
                seen.add(key)
                rows.append([a,reference(a)])
                if len(rows)==n: break
            if len(rows)!=n: raise ValueError("insufficient disjoint samples")
            cases[split]=rows
        spec={"task":name,"domain":domain,"shift_type":shift,"rule":rule,"cases":cases}
        result.append({**spec,"workload":digest(spec)})
    return result

def score(expected,observed):
    if len(expected)!=len(observed): raise ValueError("wrong answer count")
    return {"correct":sum(canonical(x)==canonical(y) for x,y in zip(expected,observed)),
            "total":len(expected),"observed":list(observed)}

def majority(rows):
    counts=Counter(canonical(y) for _,y in rows)
    return json.loads(min(counts,key=lambda k:(-counts[k],k)))
