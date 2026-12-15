"""A bootstrap agent whose Python implementation AND rewriter can evolve."""
from .genome import Genome

AGENT = """from policy import solve
from evolver import rewrite
"""

POLICY = """def solve(inputs):
    return 0
"""

EVOLVER = '''"""The mutable bootstrap synthesis strategy."""
import itertools

LEVEL = 1

def rewrite(context):
    files = context["files"]
    rows = context["train"]
    width = len(rows[0][0])
    limit = min(context["search_budget"], 10000)
    terminals = [f"inputs[{i}]" for i in range(width)] + [str(i) for i in (0,1,-1,2,-2,3,4,5,10)]
    seen = set()
    ranked = []
    def offer(expr):
        if expr in seen or len(seen) >= limit:
            return
        seen.add(expr)
        try:
            code = compile(expr, "<candidate>", "eval")
            values = [eval(code, {"__builtins__": {}, "abs":abs, "min":min, "max":max, "int":int},
                           {"inputs":tuple(x)}) for x,y in rows]
            errors = [abs(v-y) for v,(_,y) in zip(values,rows)]
        except (ArithmeticError, ValueError, TypeError):
            return
        if any(type(v) is not int or abs(v)>1000000000 for v in values):
            return
        score = (sum(e == 0 for e in errors), -sum(errors), -len(expr))
        ranked.append((score,expr))
        ranked.sort(reverse=True)
        del ranked[16:]
    for t in terminals:
        offer(t)
        offer(f"abs({t})")
        offer(f"-({t})")
    def compose(pool):
        for a,b in itertools.product(pool,repeat=2):
            for op in ("+","-","*","//","%"):
                offer(f"({a}){op}({b})")
            for fn in ("min","max"):
                offer(f"{fn}({a},{b})")
            offer(f"abs(({a})-({b}))")
            offer(f"int(({a})<({b}))")
            offer(f"int(({a})==({b}))")
            if len(seen) >= limit:
                return
    compose(terminals)
    for _ in range(min(LEVEL+1,4)):
        if len(seen) >= limit or (ranked and ranked[0][0][0] == len(rows)):
            break
        compose(list(dict.fromkeys([e for _,e in ranked[:8]]+terminals)))
    candidates = []
    for _,expr in ranked[:4]:
        new = dict(files)
        new["policy.py"] = "def solve(inputs):\\n    return " + expr + "\\n"
        new["evolver.py"] = files["evolver.py"].replace(
            f"LEVEL = {LEVEL}\\n", f"LEVEL = {min(LEVEL+1,8)}\\n", 1)
        candidates.append(new)
    return candidates
'''

def seed_genome() -> Genome:
    return Genome.from_data({"agent.py":AGENT,"policy.py":POLICY,"evolver.py":EVOLVER})
