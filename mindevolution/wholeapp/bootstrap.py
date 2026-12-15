"""A small, stateful source-rewriting application bootstrap.

This is an illustrative learning algorithm, not a general cognitive architecture.
Every application module is replaceable; external contracts are not.
"""
from ..pyrewrite.genome import Genome
from .contracts import Suite

AGENT = """from memory import initial, migrate
from scheduler import step
from evolver import propose
"""
MEMORY = """def initial():
    return {"items": {}}

def migrate(state):
    return {"items": dict(state.get("items", state.get("records", {})))}
"""
SCHEDULER = """from policy import compute

def step(state, event):
    state = {"items": dict(state["items"])}
    op = event["op"]
    if op == "put":
        state["items"][event["key"]] = event["value"]
        return state, True
    if op == "get":
        return state, state["items"].get(event["key"])
    if op == "compute":
        return state, compute(event["values"])
    raise ValueError("unknown operation")
"""
POLICY = """def compute(values):
    return 0
"""
EVALUATOR = """def choose(examples):
    return "0"
"""
EVOLVER = '''from evaluator import choose

def propose(context):
    files = dict(context["files"])
    examples = []
    for case in context["train"]:
        for event, expected in zip(case["events"], case["expected"]):
            if event["op"] == "compute":
                examples.append((event["values"], expected))
    # Upgrade the internal heuristic using a small library of alternatives.
    strategy = """def choose(examples):
    alternatives = [(lambda x: 0, "0"), (sum, "sum(values)"),
                    (len, "len(values)"), (max, "max(values)"),
                    (min, "min(values)")]
    scores = []
    for f, source in alternatives:
        try:
            scores.append((sum(f(x) == y for x, y in examples), -len(source), source))
        except (ValueError, TypeError):
            continue
    return max(scores)[2]
"""
    # Select from training only; no external evaluation data is available.
    candidates = [(lambda x: 0, "0"), (sum, "sum(values)"),
                  (len, "len(values)"), (max, "max(values)"),
                  (min, "min(values)")]
    scored = []
    for f, source in candidates:
        try:
            scored.append((sum(f(x) == y for x, y in examples), -len(source), source))
        except (ValueError, TypeError):
            continue
    expression = max(scored)[2] if scored else "0"
    files["policy.py"] = "def compute(values):\\n    return " + expression + "\\n"
    files["evaluator.py"] = strategy
    files["memory.py"] = """def initial():
    return {"records": {}, "version": 2}

def migrate(state):
    return {"records": dict(state.get("records", state.get("items", {}))), "version": 2}
"""
    files["router.py"] = """from policy import compute

def step(state, event):
    state = {"records": dict(state["records"]), "version": 2}
    operation = event["op"]
    if operation == "put":
        state["records"][event["key"]] = event["value"]
        return state, True
    if operation == "get":
        return state, state["records"].get(event["key"])
    if operation == "compute":
        return state, compute(event["values"])
    raise ValueError("unknown operation")
"""
    del files["scheduler.py"]
    files["agent.py"] = "from memory import initial, migrate\\nfrom router import step\\nfrom evolver import propose\\n"
    files["evolver.py"] = r"""from evaluator import choose

def propose(context):
    files = dict(context["files"])
    examples = [(event["values"], expected)
                for case in context["train"]
                for event, expected in zip(case["events"], case["expected"])
                if event["op"] == "compute"]
    expression = choose(examples)
    files["policy.py"] = "def compute(values):\\n    return " + expression + "\\n"
    return files
"""
    return files
'''

def seed_genome():
    return Genome.from_data({"agent.py":AGENT,"memory.py":MEMORY,"scheduler.py":SCHEDULER,
                             "policy.py":POLICY,"evaluator.py":EVALUATOR,"evolver.py":EVOLVER})

def demo_suite():
    def put(key,value):
        return {"op":"put","key":key,"value":value}
    def get(key):
        return {"op":"get","key":key}
    def compute(values):
        return {"op":"compute","values":values}
    return Suite.from_data({
        "train":[{"events":[put("alpha",7),get("alpha"),compute([2,4,8]),compute([-3,9])],
                  "expected":[True,7,14,6]}],
        "holdout":[{"events":[put("beta",{"v":4}),get("beta"),compute([11,-2,5])],
                    "expected":[True,{"v":4},14]}],
        "audit":[{"state":{"items":{"legacy":[1,2]}},"events":[get("legacy"),compute([30,2,1]),put("fresh",9),get("fresh")],
                  "expected":[[1,2],33,True,9]}]})
