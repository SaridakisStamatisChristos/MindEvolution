"""Initial mutable Python organisms. These are starting strategies, not task limits."""
from ..pyrewrite.genome import Genome
from .laws import Challenge

# Small diverse seed world genomes. Teachers may invent any valid composition.
def initial_worlds():
    x=["input"]
    item=["var","item"]
    acc=["var","acc"]
    state=["var","state"]
    lit=lambda v:["literal",v]
    return tuple(Challenge.from_data(v) for v in (
        {"schema":["int",-100,100],"rule":["add",x,lit(1)]},
        {"schema":["array",["int",-20,20],2,8],"rule":["reverse",x]},
        {"schema":["text","abcdef",3,12],"rule":["reverse",x]},
        {"schema":["record",{"a":["int",-20,20],"b":["int",-20,20]}],
         "rule":["add",["get",x,lit("a")],["get",x,lit("b")]]},
        {"schema":["graph",8,False],"rule":["path",x]},
        {"schema":["graph",8,True],"rule":["game",x]},
        {"schema":["record",{"start":["int",-20,20],"n":["int",1,12]}],
         "rule":["iterate",["get",x,lit("start")],["get",x,lit("n")],["add",state,lit(2)]]},
        {"schema":["array",["int",-20,20],2,8],
         "rule":["fold",x,lit(0),["add",acc,["mul",item,item]]]},
    ))

SOLVER = r'''import itertools
import json
import importlib
from collections import deque

STRATEGY = "compact"
DEPTH = 2
def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True)
def path(g):
    edges,s,t=g["edges"],g["start"],g["goal"]
    q=deque([s])
    parent={s:None}
    while q:
        n=q.popleft()
        if n==t:
            p=[]
            while n is not None:
                p.append(n)
                n=parent[n]
            return p[::-1]
        for v in sorted(set(edges[n])):
            if v not in parent:
                parent[v]=n
                q.append(v)
    return []
def game(g):
    edges=g["edges"]
    if any(v<=i for i,row in enumerate(edges) for v in row):
        raise ValueError("not a forward DAG")
    w=[False]*len(edges)
    for i in range(len(edges)-1,-1,-1):
        w[i]=any(not w[v] for v in edges[i])
    return min((v for v in edges[g["start"]] if not w[v]),default=-1)

def rewrite(context):
    files=context["files"]
    rows=context["train"]
    budget=min(context["search_budget"],8000)
    xs=[x for x,y in rows]
    ys=[canonical(y) for x,y in rows]
    expressions=["x","None","0","False","[]","''"]
    for y in (y for _,y in rows[:4]):
        expressions.append(repr(y))
    if all(type(x) is int for x in xs):
        expressions.extend(["abs(x)","-x","x*x"])
    if all(type(x) is dict for x in xs):
        keys=set(xs[0]).intersection(*(set(x) for x in xs[1:]))
        for k in sorted(keys):
            expressions.append("x["+repr(k)+"]")
    memory_names=[]
    for name in sorted(files):
        if name.startswith("memory_") and name.endswith(".py") and "/" not in name:
            module=name[:-3]
            try:
                donor=importlib.import_module(module)
                if callable(donor.solve):
                    memory_names.append(module)
                    expressions.append(f"{module}.solve(x)")
            except Exception:
                continue
    for e in tuple(expressions):
        if e in ("x","None","0","False","[]","''") and e!="x":
            continue
        expressions.extend([f"len({e})",f"({e})[::-1]",f"sorted({e},key=canonical)",
                            f"sum({e})",f"min({e})",f"max({e})",f"abs({e})",
                            f"[a*a for a in {e}]",f"sum(a*a for a in {e})",
                            f"[a for a in {e} if a>0]",f"path({e})",f"game({e})"])
    expressions=list(dict.fromkeys(expressions))
    seen=set()
    signatures={}
    ranked=[]
    helpers={"abs":abs,"min":min,"max":max,"sum":sum,"len":len,"sorted":sorted,
             "canonical":canonical,"path":path,"game":game}
    helpers.update({name:importlib.import_module(name) for name in memory_names})
    def offer(e):
        if e in seen or len(seen)>=budget or len(e)>1024:
            return
        seen.add(e)
        try:
            code=compile(e,"<candidate>","eval")
            values=tuple(canonical(eval(code,helpers,{"x":x})) for x in xs)
            if any(len(v)>16000 for v in values):
                return
        except Exception:
            return
        old=signatures.get(values)
        if old is not None and (len(old),old)<=(len(e),e):
            return
        signatures[values]=e
        key=(sum(a==b for a,b in zip(values,ys)),-len(e))
        ranked.append((key,e))
        ranked.sort(reverse=True)
        del ranked[16:]
    for e in expressions:
        offer(e)
    # Infer affine candidates from examples, not task identifiers.
    for e in expressions[:40]:
        try:
            code=compile(e,"<basis>","eval")
            values=[eval(code,helpers,{"x":x}) for x in xs]
            if any(type(x) is not int for x in values) or any(type(y) is not int for _,y in rows):
                continue
            v=values[0]
            y=rows[0][1]
            j=next(i for i,u in enumerate(values) if u!=v)
            dy=rows[j][1]-y
            dx=values[j]-v
            if dy%dx==0:
                a=dy//dx
                b=y-a*v
                offer(f"({a})*({e})+({b})")
        except (ValueError,TypeError,KeyError,IndexError,ArithmeticError,NameError,StopIteration):
            continue
    # Synthesize structured outputs by learning each field or position from
    # the same examples, then composing the independently fitted expressions.
    def fit_columns(columns,construct):
        if not columns:
            return
        pool=list(dict.fromkeys([e for _,e in ranked]+expressions))
        vectors=[]
        for e in pool[:200]:
            try:
                code=compile(e,"<component>","eval")
                vectors.append((e,tuple(canonical(eval(code,helpers,{"x":x})) for x in xs)))
            except Exception:
                continue
        selected=[]
        for col in columns:
            expected=tuple(canonical(v) for v in col)
            found=[e for e,v in vectors if v==expected]
            if not found:
                return
            selected.append(min(found,key=lambda e:(len(e),e)))
        offer(construct(selected))
    outputs=[y for _,y in rows]
    if outputs and all(type(y) is dict and set(y)==set(outputs[0]) for y in outputs):
        keys=sorted(outputs[0])
        fit_columns([[y[k] for y in outputs] for k in keys],
                    lambda es:"{"+",".join(repr(k)+":"+e for k,e in zip(keys,es))+"}")
    if outputs and all(type(y) is list and len(y)==len(outputs[0]) for y in outputs):
        fit_columns([[y[i] for y in outputs] for i in range(len(outputs[0]))],
                    lambda es:"["+",".join(es)+"]")
    for _ in range(DEPTH if STRATEGY=="compact" else DEPTH+1):
        if ranked and ranked[0][0][0]==len(rows):
            break
        pool=list(dict.fromkeys([e for _,e in ranked[:8]]+expressions[:20]+[str(i) for i in range(-4,5)]))
        for a,b in itertools.product(pool,repeat=2):
            for op in ("+","-","*","%","//","<","=="):
                offer(f"({a}){op}({b})")
            if len(seen)>=budget or (ranked and ranked[0][0][0]==len(rows)):
                break
        if len(seen)>=budget:
            break
    if not ranked:
        return []
    result=[]
    for i,(_,expr) in enumerate(ranked[:3]):
        new=dict(files)
        imports="".join("import "+name+"\n" for name in memory_names if name in expr)
        new["policy.py"]="from learner import canonical,path,game\n"+imports+"def solve(x):\n    return "+expr+"\n"
        if i==0:
            alternative="wide" if STRATEGY=="compact" else "compact"
            new["learner.py"]=files["learner.py"].replace(
                f'STRATEGY = "{STRATEGY}"',f'STRATEGY = "{alternative}"',1).replace(
                f"DEPTH = {DEPTH}\n",f"DEPTH = {DEPTH+1}\n",1)
        result.append(new)
    return result
'''

def solver(strategy="compact"):
    if strategy not in ("compact","wide"):
        raise ValueError("unknown seed strategy")
    source=SOLVER.replace('STRATEGY = "compact"',f'STRATEGY = "{strategy}"',1)
    return Genome.from_data({"agent.py":"from policy import solve\nfrom learner import rewrite\n",
                             "policy.py":"def solve(x):\n    return None\n","learner.py":source})

TEACHER = r'''import copy
import random

MODE = "compose"
REVISION = 0
def invent(context):
    rng=random.Random(context["seed"])
    parents=context["worlds"]
    results=[]
    for parent in rng.sample(parents,min(context["proposal_limit"],len(parents))):
        spec=copy.deepcopy(parent)
        rule=spec["rule"]
        schema=spec["schema"]
        if MODE=="compose":
            # Output compositions are independent of input representation.
            wrapped=rng.choice([["list",rule,["input"]],
                                ["record",{"answer":rule,"observation":["input"]}],
                                ["eq",rule,["input"]]])
            spec["rule"]=wrapped
        elif MODE=="structure":
            # Evolve input structure and lift the existing rule into a field.
            def lift(node):
                if type(node) is dict:
                    return {k:lift(v) for k,v in node.items()}
                if type(node) is list:
                    if node==["input"]:
                        return ["get",["input"],["literal","payload"]]
                    if node and node[0]=="literal":
                        return node
                    return [lift(v) for v in node]
                return node
            spec["schema"]=["record",{"payload":schema,"noise":["int",-10,10]}]
            spec["rule"]=lift(rule)
        elif MODE=="recombine":
            # Cross two unrelated worlds by constructing a joint observation
            # and returning the independently computed subproblem answers.
            other=copy.deepcopy(rng.choice(parents))
            def project(node,field):
                if type(node) is dict:
                    return {k:project(v,field) for k,v in node.items()}
                if type(node) is list:
                    if node==["input"]:
                        return ["get",["input"],["literal",field]]
                    if node and node[0]=="literal":
                        return node
                    return [project(v,field) for v in node]
                return node
            spec["schema"]=["record",{"left":schema,"right":other["schema"]}]
            spec["rule"]=["record",{"left":project(rule,"left"),
                                    "right":project(other["rule"],"right")}]
        else:
            # Evolve a simulation rule over a new state initialized by the
            # parent computation. The iteration horizon is heritable.
            spec["rule"]=["iterate",rule,["literal",1+REVISION%7],
                          ["list",["var","state"]]]
        results.append(spec)
    # Self-modification produces genuinely distinct source descendants.
    child=dict(context["files"])
    modes=["compose","structure","recombine","simulate"]
    alternative=modes[(modes.index(MODE)+1+rng.randrange(3))%len(modes)]
    child["agent.py"]=child["agent.py"].replace(f'MODE = "{MODE}"',f'MODE = "{alternative}"',1).replace(
        f"REVISION = {REVISION}\n",f"REVISION = {REVISION+1}\n",1)
    return {"challenges":results,"offspring":[child]}
'''

def teacher(mode="compose"):
    if mode not in ("compose","structure","recombine","simulate"):
        raise ValueError("unknown seed teacher")
    return Genome.from_data({"agent.py":TEACHER.replace('MODE = "compose"',f'MODE = "{mode}"',1)})
