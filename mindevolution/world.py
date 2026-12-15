"""Finite simulated environments and independently evaluated learned policies."""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass
import random

from .goals import Case, Goal
from .program import Expr, integer
from .search import synthesize
from .store import Store

@dataclass(frozen=True, slots=True)
class World:
    observations: tuple[tuple[int, ...], ...]
    transitions: tuple[tuple[int, ...], ...]
    targets: frozenset[int]

    def __post_init__(self):
        n = len(self.observations)
        if not 3 <= n <= 256 or len(self.transitions) != n:
            raise ValueError("world must have 3..256 states")
        if type(self.observations) is not tuple or type(self.transitions) is not tuple or type(self.targets) is not frozenset:
            raise ValueError("immutable world required")
        if not self.targets or len(self.targets) >= n-1 or any(type(i) is not int or not 0 <= i < n for i in self.targets):
            raise ValueError("invalid terminal states")
        width = len(self.observations[0])
        actions = len(self.transitions[0])
        if not 1 <= width <= 8 or not 2 <= actions <= 8:
            raise ValueError("invalid world dimensions")
        for obs, edges in zip(self.observations,self.transitions):
            if type(obs) is not tuple or len(obs) != width or type(edges) is not tuple or len(edges) != actions:
                raise ValueError("inconsistent observation or action dimensions")
            for x in obs:
                integer(x)
            if any(type(dst) is not int or not 0 <= dst < n for dst in edges):
                raise ValueError("transition outside world")
        if len(set(self.observations)) != n:
            raise ValueError("observations must distinguish states")

    def data(self):
        return {"observations":[list(o) for o in self.observations],
                "transitions":[list(t) for t in self.transitions],
                "targets":sorted(self.targets)}

    @classmethod
    def from_data(cls, data):
        if type(data) is not dict or set(data) != {"observations","transitions","targets"}:
            raise ValueError("invalid world specification")
        return cls(tuple(tuple(o) for o in data["observations"]),
                   tuple(tuple(t) for t in data["transitions"]),frozenset(data["targets"]))

    def nonregression(self, old: Expr, new: Expr):
        before, after = self.evaluate(old),self.evaluate(new)
        return all(not ok or (after[state][0] and after[state][1] <= steps)
                   for state,(ok,steps) in before.items())

    def distances(self):
        parents = [[] for _ in self.observations]
        for src, edges in enumerate(self.transitions):
            for dst in edges:
                parents[dst].append(src)
        dist = {target:0 for target in self.targets}
        queue = deque(sorted(self.targets))
        while queue:
            dst = queue.popleft()
            for src in parents[dst]:
                if src not in dist:
                    dist[src] = dist[dst]+1
                    queue.append(src)
        return dist

    def curriculum(self, name: str, seed: int = 17) -> Goal:
        dist = self.distances()
        cases = []
        for state in sorted(dist):
            if state in self.targets:
                continue
            edges = self.transitions[state]
            action = next(i for i,dst in enumerate(edges) if dist.get(dst) == dist[state]-1)
            cases.append(Case(self.observations[state],action))
        if len(cases) < 2:
            raise ValueError("insufficient reachable nonterminal states")
        random.Random(seed).shuffle(cases)
        split = max(1,min(len(cases)-1,len(cases)*3//5))
        return Goal(name,tuple(cases[:split]),tuple(cases[split:]))

    def rollout(self, policy: Expr, start: int) -> tuple[bool,int]:
        if type(start) is not int or not 0 <= start < len(self.observations):
            raise ValueError("invalid start")
        policy.validate(len(self.observations[0]))
        state = start
        seen = set()
        for steps in range(len(self.observations)+1):
            if state in self.targets:
                return True,steps
            if state in seen:
                return False,steps
            seen.add(state)
            action = policy.run(self.observations[state])
            if not 0 <= action < len(self.transitions[state]):
                return False,steps
            state = self.transitions[state][action]
        return False,len(self.observations)

    def evaluate(self, policy: Expr):
        return {state:self.rollout(policy,state) for state in sorted(self.distances()) if state not in self.targets}

def learn_world(store: Store, world: World, *, name: str, budget: int = 5000, seed: int = 17):
    goal = world.curriculum(name)
    store.register(goal,world=world)
    revision, incumbent = store.current(name)
    result = synthesize(goal.train,incumbent,budget=budget,seed=seed)
    before, proposed = world.evaluate(incumbent),world.evaluate(result.program)
    safe = all(not ok or (proposed[state][0] and proposed[state][1] <= steps)
               for state,(ok,steps) in before.items())
    detail = {"evaluations":result.evaluations,"world_before":sum(ok for ok,_ in before.values()),
              "world_candidate":sum(ok for ok,_ in proposed.values()),"world_starts":len(before)}
    accepted = store.promote(name,revision,result.program,detail)
    current = world.evaluate(store.current(name)[1])
    return {"accepted":accepted,"rollout_gate":safe,**detail,
            "world_after":sum(ok for ok,_ in current.values()),
            "policy":store.current(name)[1].data()}

def line_world(radius: int = 10) -> World:
    if type(radius) is not int or not 1 <= radius <= 100:
        raise ValueError("radius must be 1..100")
    size = 2*radius+1
    return World(tuple((i-radius,) for i in range(size)),
                 tuple((max(0,i-1),min(size-1,i+1)) for i in range(size)),frozenset({radius}))
