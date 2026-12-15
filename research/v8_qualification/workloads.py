"""Fresh, deterministic paired tasks; no engine dependency."""
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from research.genesis_domains.protocol import bank as domain_bank

def manifest():
    return json.loads(Path(__file__).with_name("manifest.json").read_text())

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

def write_json(path,x):
    p=Path(path)
    tmp=p.with_suffix(p.suffix+".tmp")
    tmp.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(p)

def rng_for(seed,name):
    return random.Random(int(digest([seed,name])[:16],16))

def build(seed):
    tasks=[]
    def add(name,group,inputs,fn,*,n=8,preserved=False):
        rows=[[x,fn(x)] for x in inputs]
        if len(rows)!=4*n or len({canonical(x) for x,_ in rows})!=4*n:
            raise ValueError("non-disjoint workload")
        cases={k:rows[i*n:(i+1)*n] for i,k in enumerate(("train","holdout","audit","shift"))}
        spec={"task":name,"group":group,"preserved":preserved,"cases":cases}
        tasks.append({**spec,"workload":digest(spec)})
    # Scalar/vector inputs are identical across V1/V3/V8. Fresh coefficients
    # vary by seed, and ordinary inputs are sign-balanced.
    defs={
        "simple_affine":(1,lambda v:2*v[0]+1,True),
        "simple_distance":(2,lambda v:abs(v[0]-v[1]),True),
        "simple_quadratic":(1,lambda v:v[0]*v[0]+v[0],True),
        "simple_maximum":(2,lambda v:max(v),True),
        "simple_xor":(2,lambda v:int((v[0]<0)!=(v[1]<0)),True),
    }
    rng=rng_for(seed,"coefficients")
    a,b,c=(rng.choice([-7,-5,-3,2,4,6]) for _ in range(3))
    d=rng.choice([3,5,7,9])
    defs.update({
        "offset_distance":(2,lambda v:abs(v[0]-v[1])+d,False),
        "quadratic":(1,lambda v:a*v[0]**2+b*v[0]+c,False),
        "cubic":(1,lambda v:a*v[0]**3+b*v[0]**2+c*v[0]+d,False),
        "piecewise":(1,lambda v:a*v[0]+b if v[0]<0 else c*v[0]+d,False),
        "predicate":(2,lambda v:int((v[0]<b)!=(v[1]<c)),False),
    })
    for name,(width,fn,preserved) in sorted(defs.items()):
        r=rng_for(seed,name)
        points=r.sample(range(-80,0),24)+r.sample(range(1,81),24)
        ordinary=[]
        # balance signs in each split
        for i in range(3):
            block=points[i*8:(i+1)*8]+points[24+i*8:24+(i+1)*8]
            r.shuffle(block)
            ordinary.extend([[x]+[r.randint(-80,80) for _ in range(width-1)] for x in block])
        shift=[[x]+[r.choice((-1,1))*r.randint(101,300) for _ in range(width-1)]
               for x in r.sample(range(-300,-100),8)+r.sample(range(101,301),8)]
        r.shuffle(shift)
        add(name,"arithmetic",ordinary+shift,fn,n=16,preserved=preserved)
    # Fresh field names and noise; depths count path edges.
    for depth in (2,4):
        for kind in ("scalar","sequence"):
            name=f"nested_{kind}_{depth}"
            r=rng_for(seed,name)
            keys=["field_"+str(r.randrange(10**7)) for _ in range(depth)]
            values=r.sample(range(-90,91),24)+r.sample(range(101,301),8)
            xs=[]
            ys={}
            for i,v in enumerate(values):
                raw=v if kind=="scalar" else [v,r.randint(-70,70),r.randint(-70,70)]
                target=3*v-11 if kind=="scalar" else sum(raw)
                obj=raw
                for key in reversed(keys):
                    obj={key:obj,"noise":r.randint(-90,90)}
                xs.append(obj)
                ys[canonical(obj)]=target
            add(name,"nested",xs,lambda x:ys[canonical(x)])
    for width in (1,2,4,8):
        name=f"affine_list_{width}"
        r=rng_for(seed,name)
        xs=r.sample(range(-90,91),24)+r.sample(range(101,301),8)
        co=[(r.choice([-7,-3,2,5]),r.randint(-12,12)) for _ in range(width)]
        add(name,"composition",xs,lambda x:[a*x+b for a,b in co])
    r=rng_for(seed,"heterogeneous")
    xs=r.sample(range(-90,91),24)+r.sample(range(101,301),8)
    add("heterogeneous_record","composition",xs,lambda x:{"a":[2*x+3,x*x],"b":-3*x+7})
    ds={"samples_per_split":8,"tasks":["array_reverse","array_squares","graph_game","graph_path","positive_filter","record_sum","text_reverse","wrapped_sum"]}
    for spec in domain_bank(seed,ds):
        if spec["task"]=="wrapped_sum": continue
        row={"task":spec["task"],"group":"domains","preserved":True,"cases":spec["cases"]}
        tasks.append({**row,"workload":digest(row)})
    return tasks

def scope(seed,engine,m):
    return [t for t in build(seed) if t["group"] in m["engines"][engine]["scope"]]

def measure(rows,observed):
    if len(rows)!=len(observed): raise ValueError("answer count")
    result=[]
    for (_,y),a in zip(rows,observed):
        if "invalid" in a:
            result.append({"invalid":True,"correct":False,"reason":str(a.get("reason","invalid"))[:160]})
        else:
            result.append({"observed":a["observed"],"correct":canonical(y)==canonical(a["observed"])})
    return {"correct":sum(x["correct"] for x in result),"total":len(rows),
            "invalid":sum(x.get("invalid",False) for x in result),"observations":result}

def control(spec,split,kind):
    rows=spec["cases"]
    train=rows["train"]
    if kind=="majority":
        counts=Counter(canonical(y) for _,y in train)
        output=json.loads(min(counts,key=lambda k:(-counts[k],k)))
        vals=[output]*len(rows[split])
    elif kind=="zero":
        vals=[0]*len(rows[split])
    elif kind=="nearest" and spec["group"]=="arithmetic":
        vals=[min(train,key=lambda r:(sum(abs(a-b) for a,b in zip(r[0],x)),r[0]))[1] for x,_ in rows[split]]
    else: raise ValueError("unsupported control")
    return measure(rows[split],[{"observed":v} for v in vals])
