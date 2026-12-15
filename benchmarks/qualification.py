"""Fresh-seed benchmark, separate from search and promotion evidence."""
import json
import tempfile
from pathlib import Path
from mindevolution.agent import Agent
from mindevolution.goals import demo_goals, evaluate
from mindevolution.store import Store

def main():
    report = []
    with tempfile.TemporaryDirectory() as tmp, Store(Path(tmp)/"benchmark.db") as store:
        agent = Agent(store)
        goals = demo_goals(17)
        fresh = {g.name:g for g in demo_goals(991)}
        for goal in goals:
            store.register(goal)
            trained_inputs = {c.inputs for c in goal.train+goal.holdout}
            external = tuple(c for c in fresh[goal.name].train+fresh[goal.name].holdout
                             if c.inputs not in trained_inputs)
            before = evaluate(store.current(goal.name)[1],external)
            result = agent.evolve(goal.name,budget=5000,seed=17)
            after = evaluate(store.current(goal.name)[1],external)
            report.append({"goal":goal.name,"accepted":result["accepted"],
                           "before":before.data(),"after":after.data(),
                           "program":result["state"]["program"],
                           "evaluations":result["evaluations"]})
    print(json.dumps(report,indent=2))
    if sum(r["after"]["correct"] for r in report) <= sum(r["before"]["correct"] for r in report):
        raise SystemExit("external benchmark did not improve")

if __name__ == "__main__":
    main()
