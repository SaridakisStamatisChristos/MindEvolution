"""Sense, reflect, propose, qualify and revise cognitive capability programs."""
from __future__ import annotations
from .goals import evaluate
from .search import synthesize
from .store import Store

class Agent:
    def __init__(self, store: Store):
        self.store = store

    def act(self, goal: str, inputs: tuple[int, ...]) -> int:
        if len(inputs) != self.store.goal(goal).width:
            raise ValueError("input width mismatch")
        return self.store.current(goal)[1].run(inputs)

    def reflect(self, name: str) -> dict:
        goal = self.store.goal(name)
        revision, expr = self.store.current(name)
        return {"goal":name,"revision":revision,"digest":expr.digest,
                "program":expr.data(),"train":evaluate(expr,goal.train).data(),
                "holdout":evaluate(expr,goal.holdout).data()}

    def evolve(self, name: str, *, budget: int = 5000, seed: int = 0) -> dict:
        goal = self.store.goal(name)
        revision, incumbent = self.store.current(name)
        library = []
        for other in self.store.names():
            if other != name and self.store.goal(other).width == goal.width:
                library.append(self.store.current(other)[1])
        result = synthesize(goal.train,incumbent,budget=budget,seed=seed,library=tuple(library))
        detail = {"evaluations":result.evaluations,"niches":result.niches,"seed":seed,"budget":budget}
        accepted = self.store.promote(name,revision,result.program,detail)
        return {"accepted":accepted,**detail,"state":self.reflect(name)}

    def cycle(self, *, budget: int = 5000, seed: int = 0, rounds: int = 1):
        if type(rounds) is not int or not 1 <= rounds <= 20:
            raise ValueError("rounds must be 1..20")
        results = []
        for i in range(rounds):
            names = sorted(self.store.names(),key=lambda n: (
                self.reflect(n)["train"]["correct"]/self.reflect(n)["train"]["total"],n))
            for j,name in enumerate(names):
                results.append(self.evolve(name,budget=budget,seed=seed+i*len(names)+j))
        return results

    def pipeline(self, stages: tuple[str, ...], inputs: tuple[int, ...]) -> int:
        if not 1 <= len(stages) <= 32:
            raise ValueError("pipeline must have 1..32 stages")
        for stage in stages:
            result = self.act(stage,inputs)
            inputs = (result,)
        return result
