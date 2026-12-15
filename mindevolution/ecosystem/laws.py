"""Trusted compositional world laws.

The untrusted teacher produces data, not host-executable oracle code.
All values and rules are finite JSON; the interpreter has explicit work limits.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hashlib
import json
import random
import math

class LawError(ValueError):
    pass

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def validate_value(value):
    stack=[(value,0)]
    count=0
    while stack:
        x,d=stack.pop()
        count+=1
        if d>20 or count>4096:
            raise LawError("JSON structure exceeds resource budget")
        if x is None or type(x) is bool:
            continue
        if type(x) in (int,float):
            if (type(x) is float and not math.isfinite(x)) or abs(x)>10**12:
                raise LawError("number outside numeric domain")
        elif type(x) is str:
            if len(x)>4096:
                raise LawError("string exceeds resource budget")
        elif type(x) is list:
            if len(x)>256:
                raise LawError("array exceeds resource budget")
            stack.extend((v,d+1) for v in x)
        elif type(x) is dict:
            if len(x)>128 or any(type(k) is not str or len(k)>128 for k in x):
                raise LawError("invalid record")
            stack.extend((v,d+1) for v in x.values())
        else:
            raise LawError("only JSON null, Boolean, integer, string, array and object values")
    if len(canonical(value))>65536:
        raise LawError("JSON byte budget exceeded")
    return value

def equal(a,b):
    return canonical(a)==canonical(b)

def int_value(x):
    if type(x) is not int:
        raise LawError("integer required")
    return x

def number(x):
    if type(x) not in (int,float):
        raise LawError("number required")
    return x

def seq(x):
    if type(x) not in (str,list):
        raise LawError("sequence required")
    return x

def bool_value(x):
    if type(x) is not bool:
        raise LawError("Boolean required")
    return x

def graph_data(g):
    if type(g) is not dict or set(g)!={"edges","start","goal"}:
        raise LawError("graph schema")
    edges=g["edges"]
    if type(edges) is not list or not 1<=len(edges)<=64:
        raise LawError("invalid graph size")
    n=len(edges)
    if any(type(row) is not list or any(type(v) is not int or not 0<=v<n for v in row) for row in edges):
        raise LawError("invalid graph edge")
    s,t=g["start"],g["goal"]
    if type(s) is not int or type(t) is not int or not 0<=s<n or not 0<=t<n:
        raise LawError("invalid graph endpoints")
    return edges,s,t

def shortest_path(graph):
    edges,s,t=graph_data(graph)
    parent={s:None}
    queue=deque([s])
    while queue:
        node=queue.popleft()
        if node==t:
            result=[]
            while node is not None:
                result.append(node)
                node=parent[node]
            return result[::-1]
        for dst in sorted(set(edges[node])):
            if dst not in parent:
                parent[dst]=node
                queue.append(dst)
    return []

def winning_move(graph):
    """Normal-play acyclic game: terminal is losing, lowest winning move."""
    edges,s,_=graph_data(graph)
    if any(v<=i for i,row in enumerate(edges) for v in row):
        raise LawError("game graph must be a DAG ordered by node")
    winning=[False]*len(edges)
    for i in range(len(edges)-1,-1,-1):
        winning[i]=any(not winning[v] for v in edges[i])
    return min((v for v in edges[s] if not winning[v]),default=-1)

def sample(schema,rng,depth=0,budget=None):
    if budget is None:
        budget=[4096]
    budget[0]-=1
    if budget[0]<0 or depth>12 or type(schema) is not list or not schema:
        raise LawError("invalid input schema")
    k,*args=schema
    if k=="int" and len(args)==2:
        lo,hi=map(int_value,args)
        if not -10**6<=lo<=hi<=10**6:
            raise LawError("invalid integer interval")
        return rng.randint(lo,hi)
    if k=="decimal" and len(args)==3:
        lo,hi,scale=map(int_value,args)
        if not -10**6<=lo<=hi<=10**6 or not 1<=scale<=10000:
            raise LawError("invalid decimal grid")
        return rng.randint(lo,hi)/scale
    if k=="bool" and not args:
        return bool(rng.randrange(2))
    if k=="text" and len(args)==3:
        alphabet,lo,hi=args
        if type(alphabet) is not str or not 1<=len(alphabet)<=128 or not 0<=int_value(lo)<=int_value(hi)<=128:
            raise LawError("invalid text schema")
        return "".join(rng.choice(alphabet) for _ in range(rng.randint(lo,hi)))
    if k=="array" and len(args)==3:
        child,lo,hi=args
        if not 0<=int_value(lo)<=int_value(hi)<=64:
            raise LawError("invalid array interval")
        return [sample(child,rng,depth+1,budget) for _ in range(rng.randint(lo,hi))]
    if k=="record" and len(args)==1:
        fields=args[0]
        if type(fields) is not dict or not 1<=len(fields)<=16:
            raise LawError("invalid record schema")
        return {key:sample(fields[key],rng,depth+1,budget) for key in sorted(fields)}
    if k=="choice" and len(args)==1:
        values=args[0]
        if type(values) is not list or not 1<=len(values)<=64:
            raise LawError("invalid choice")
        return validate_value(rng.choice(values))
    if k=="graph" and len(args)==2:
        n,dag=args
        if not 3<=int_value(n)<=32 or type(dag) is not bool:
            raise LawError("invalid graph schema")
        edges=[]
        for i in range(n):
            pool=[j for j in range(n) if (j>i if dag else j!=i)]
            edges.append([j for j in pool if rng.randrange(4)==0])
        return {"edges":edges,"start":rng.randrange(n),"goal":rng.randrange(n)}
    raise LawError("unknown or malformed input schema")

def evaluate(rule, value, *, fuel=20000):
    """Lexical composition, conditionals, folds and repeated transitions.

    Rules use explicit AST arrays; there is no eval, import or host callback.
    """
    validate_value(value)
    validate_value(rule)
    remaining=fuel
    def run(node,env,depth=0):
        nonlocal remaining
        remaining-=1
        if remaining<0 or depth>40:
            raise LawError("oracle computation exceeds budget")
        if type(node) is not list or not node or type(node[0]) is not str:
            raise LawError("malformed rule")
        op,*a=node
        def child(x): return run(x,env,depth+1)
        if op=="input" and not a: return value
        if op=="literal" and len(a)==1: return a[0]
        if op=="var" and len(a)==1 and type(a[0]) is str and a[0] in env: return env[a[0]]
        if op=="if" and len(a)==3:
            return child(a[1] if bool_value(child(a[0])) else a[2])
        if op in ("map","filter") and len(a)==2:
            result=[]
            for item in seq(child(a[0])):
                v=run(a[1],{**env,"item":item},depth+1)
                if op=="map":
                    result.append(v)
                elif bool_value(v):
                    result.append(item)
            return validate_value(result)
        if op=="fold" and len(a)==3:
            acc=child(a[1])
            for item in seq(child(a[0])):
                acc=validate_value(run(a[2],{**env,"item":item,"acc":acc},depth+1))
            return acc
        if op=="iterate" and len(a)==3:
            state,n=child(a[0]),int_value(child(a[1]))
            if not 0<=n<=128:
                raise LawError("invalid simulation horizon")
            for step in range(n):
                state=validate_value(run(a[2],{**env,"state":state,"step":step},depth+1))
            return state
        if op=="record" and len(a)==1 and type(a[0]) is dict:
            return validate_value({k:child(v) for k,v in a[0].items()})
        if op=="list":
            return validate_value([child(x) for x in a])
        v=[child(x) for x in a]
        if op=="get" and len(v)==2:
            obj,key=v
            if type(obj) is dict and type(key) is str and key in obj:
                return obj[key]
            if type(obj) in (str,list) and type(key) is int and 0<=key<len(obj):
                return obj[key]
            raise LawError("invalid projection")
        if op in ("add","sub","mul","mod","div","lt") and len(v)==2:
            x,y=map(number,v)
            if op=="add": return validate_value(x+y)
            if op=="sub": return validate_value(x-y)
            if op=="mul": return validate_value(x*y)
            if op=="mod": return x%y if y else 0
            if op=="div": return x//y if y else 0
            return x<y
        if op=="eq" and len(v)==2: return equal(*v)
        if op=="not" and len(v)==1: return not bool_value(v[0])
        if op=="abs" and len(v)==1: return abs(number(v[0]))
        if op=="len" and len(v)==1 and type(v[0]) in (str,list,dict): return len(v[0])
        if op=="reverse" and len(v)==1: return seq(v[0])[::-1]
        if op=="sort" and len(v)==1:
            a=seq(v[0])
            return sorted(a,key=canonical)
        if op=="sum" and len(v)==1: return validate_value(sum(map(number,seq(v[0]))))
        if op=="concat" and len(v)==2 and type(v[0]) is type(v[1]) and type(v[0]) in (str,list):
            return validate_value(v[0]+v[1])
        if op=="path" and len(v)==1: return shortest_path(v[0])
        if op=="game" and len(v)==1: return winning_move(v[0])
        raise LawError("unknown or malformed operator: "+op)
    return validate_value(run(rule,{}))

@dataclass(frozen=True,slots=True)
class Challenge:
    """Canonical serialized genotype prevents mutable nested state aliasing."""
    encoding: str
    @classmethod
    def from_data(cls,data):
        if type(data) is not dict or set(data)!={"schema","rule"}:
            raise LawError("challenge must contain schema and rule")
        validate_value(data)
        return cls(canonical(data))
    def __post_init__(self):
        if type(self.encoding) is not str or len(self.encoding)>65536:
            raise LawError("invalid challenge encoding")
        data=json.loads(self.encoding)
        if type(data) is not dict or set(data)!={"schema","rule"} or canonical(data)!=self.encoding:
            raise LawError("noncanonical challenge")
        validate_value(data)
    def data(self): return json.loads(self.encoding)
    @property
    def id(self): return hashlib.sha256(self.encoding.encode()).hexdigest()
    def cases(self,seed,count,*,exclude=()):
        if not 6<=count<=96:
            raise LawError("invalid evaluation sample budget")
        rng=random.Random(seed)
        spec=self.data()
        seen={canonical(x) for x in exclude}
        rows=[]
        for _ in range(count*48):
            x=validate_value(sample(spec["schema"],rng))
            key=canonical(x)
            if key in seen: continue
            seen.add(key)
            rows.append((x,evaluate(spec["rule"],x)))
            if len(rows)==count: break
        if len(rows)!=count or len({canonical(y) for _,y in rows})<2:
            raise LawError("insufficient input or output diversity")
        if all(equal(x,y) for x,y in rows):
            raise LawError("identity-only challenge is trivial")
        return tuple(rows)
