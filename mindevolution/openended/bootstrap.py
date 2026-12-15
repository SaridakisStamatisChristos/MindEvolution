"""Mutable bootstrap strategies for broader program discovery.

All synthesis code in EVOLVER runs inside the existing disposable runner.
It produces general Python source, not a trusted-host expression interpreter.
"""
from ..pyrewrite.genome import Genome

AGENT = "from policy import solve\nfrom evolver import rewrite\n"
POLICY = "def solve(inputs):\n    return 0\n"
EVOLVER = '''import itertools

STRATEGY = "beam"
DEPTH = 3

def rewrite(context):
    files = context["files"]
    rows = [(tuple(x),y) for x,y in context["train"]]
    width = len(rows[0][0])
    budget = min(10000,context["search_budget"])
    terminals = [f"inputs[{i}]" for i in range(width)] + [str(i) for i in range(-10,11)]
    observed = {}
    seen = set()
    ranked = []
    predicates = []
    def offer(expr):
        if len(seen)>=budget or expr in seen or len(expr)>512:
            return
        seen.add(expr)
        try:
            code = compile(expr,"<synthesis>","eval")
            values = tuple(eval(code,{"__builtins__":{},"abs":abs,"min":min,"max":max,"int":int},
                                {"inputs":x}) for x,y in rows)
            if any(type(v) is not int or abs(v)>1000000000 for v in values):
                return
        except (ArithmeticError,ValueError,TypeError):
            return
        prior=observed.get(values)
        if prior is not None and (len(prior),prior)<=(len(expr),expr):
            return
        observed[values]=expr
        errors=tuple(abs(v-y) for v,(_,y) in zip(values,rows))
        score=(sum(e==0 for e in errors),-sum(errors),-len(expr))
        ranked.append((score,expr))
        ranked.sort(reverse=True)
        del ranked[24:]
        if all(v in (0,1) for v in values):
            predicates.append((score,expr))
            predicates.sort(reverse=True)
            del predicates[24:]
    def perfect():
        return ranked and ranked[0][0][0]==len(rows)
    def compose(pool,stop):
        for a,b in itertools.product(pool,repeat=2):
            for op in ("+","-","*"):
                offer(f"({a}){op}({b})")
            for fn in ("min","max"):
                offer(f"{fn}({a},{b})")
            offer(f"abs(({a})-({b}))")
            offer(f"int(({a})<({b}))")
            offer(f"int(({a})==({b}))")
            if len(seen)>=stop or perfect():
                return
    for term in terminals:
        offer(term)
        offer(f"abs({term})")
    # Seed a generic basis of input comparisons and products.
    xs=terminals[:width]
    for x in xs:
        for t in terminals:
            offer(f"({x})*({t})")
            offer(f"({x})+({t})")
            offer(f"int(({x})<({t}))")
    if STRATEGY=="predicates" or all(y in (0,1) for _,y in rows):
        ps=[expr for _,expr in predicates]
        for a,b in itertools.product(ps,repeat=2):
            for op in ("^","&","|"):
                offer(f"({a}){op}({b})")
            if perfect() or len(seen)>=budget//2:
                break
    if not perfect() and STRATEGY=="conditional":
        ps=[expr for _,expr in predicates[:8]]
        values=[e for _,e in ranked[:8]]+xs
        for cond,a,b in itertools.product(ps,values,values):
            offer(f"({a}) if ({cond}) else ({b})")
            if perfect() or len(seen)>=budget//2:
                break
    for i in range(DEPTH):
        if perfect() or len(seen)>=budget:
            break
        pool=list(dict.fromkeys([e for _,e in ranked[:10]]+terminals))
        compose(pool,min(budget,max(len(seen)+1,budget*(i+1)//DEPTH)))
    if not ranked:
        return []
    choices=[STRATEGY]+[s for s in ("beam","predicates","conditional") if s!=STRATEGY]
    result=[]
    # Distinct competing rewriters inherit the discovered solver.
    for i,strategy in enumerate(choices):
        new=dict(files)
        new["policy.py"]="def solve(inputs):\\n    return "+ranked[0][1]+"\\n"
        new["evolver.py"]=files["evolver.py"].replace(
            f'STRATEGY = "{STRATEGY}"',f'STRATEGY = "{strategy}"',1).replace(
            f"DEPTH = {DEPTH}\\n",f"DEPTH = {min(DEPTH+1,6)}\\n",1)
        result.append(new)
    if len(ranked)>1:
        new=dict(files)
        new["policy.py"]="def solve(inputs):\\n    return "+ranked[1][1]+"\\n"
        result.append(new)
    return result[:4]
'''

def bootstrap(strategy="beam"):
    if strategy not in ("beam","predicates","conditional"):
        raise ValueError("unknown bootstrap strategy")
    evolver=EVOLVER.replace('STRATEGY = "beam"',f'STRATEGY = "{strategy}"',1)
    return Genome.from_data({"agent.py":AGENT,"policy.py":POLICY,"evolver.py":evolver})
