"""Illustrative reviewed seed with two explicit architecture alternatives."""
from ..pyrewrite.genome import Genome
from ..wholeapp.bootstrap import seed_genome as base_seed

EXPERIMENT = '''from evolver import propose as base_proposal

def propose(context):
    files = base_proposal(context)
    if context.get("research", {}).get("trial", 0) % 2:
        # Alternative stateful dispatch implementation. This is a deliberately
        # supplied hypothesis, not a claim of spontaneous architecture invention.
        files["router.py"] = """from policy import compute

class Router:
    def __init__(self, state):
        self.state = {"records": dict(state["records"]), "version": 2}

    def put(self, event):
        self.state["records"][event["key"]] = event["value"]
        return True

    def get(self, event):
        return self.state["records"].get(event["key"])

    def calculate(self, event):
        return compute(event["values"])

    def dispatch(self, event):
        actions = {"put": self.put, "get": self.get, "compute": self.calculate}
        return self.state, actions[event["op"]](event)

def step(state, event):
    return Router(state).dispatch(event)
"""
    files.pop("experiment.py", None)
    return files
'''

def seed_genome():
    files=base_seed().data()
    files["experiment.py"]=EXPERIMENT
    files["agent.py"]=files["agent.py"].replace("from evolver import propose","from experiment import propose")
    return Genome.from_data(files)
