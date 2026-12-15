"""Procedural task families, disjoint evidence, and adaptive difficulty."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import random

from ..goals import Case, Goal

FAMILIES = ("affine", "polynomial", "distance", "predicate", "piecewise", "navigation")
MAX_LEVEL = 8

def derive_seed(seed: int, namespace: str, index: int) -> int:
    return int.from_bytes(hashlib.sha256(f"{seed}:{namespace}:{index}".encode()).digest()[:8], "big")

@dataclass(frozen=True, slots=True)
class Task:
    family: str
    level: int
    seed: int
    goal: Goal
    external: tuple[Case, ...]

    @property
    def key(self) -> str:
        return self.goal.name

    def __post_init__(self):
        if self.family not in FAMILIES or not 1 <= self.level <= MAX_LEVEL:
            raise ValueError("invalid task family or level")
        seen = {c.inputs for c in self.goal.train + self.goal.holdout}
        if not self.external or len(self.external) > 256:
            raise ValueError("invalid external evidence")
        for c in self.external:
            if len(c.inputs) != self.goal.width or c.inputs in seen:
                raise ValueError("overlapping or incompatible external evidence")
            seen.add(c.inputs)

    def data(self):
        return {"family":self.family,"level":self.level,"seed":self.seed,
                "goal":self.goal.data(),"external":[[list(c.inputs),c.expected] for c in self.external]}

    @classmethod
    def from_data(cls,data):
        return cls(data["family"],data["level"],data["seed"],Goal.from_data(data["goal"]),
                   tuple(Case(tuple(x),y) for x,y in data["external"]))

def make_task(family: str, level: int, seed: int) -> Task:
    if family not in FAMILIES or type(level) is not int or not 1 <= level <= MAX_LEVEL:
        raise ValueError("invalid family or difficulty")
    rng = random.Random(seed)
    width = 2 if family in ("distance","predicate","navigation") else 1
    a = rng.choice([i for i in range(-level-1,level+2) if i not in (0,1)])
    b = rng.randint(-level,level)
    c = rng.choice((-1,1)) * rng.randint(1,level)
    threshold = rng.randint(-level,level)
    if family == "affine":
        oracle = lambda x: a*x[0]+b
    elif family == "polynomial":
        oracle = lambda x: a*x[0]*x[0]+b*x[0]+(c if level>1 else 0)
    elif family == "distance":
        oracle = lambda x: abs(x[0]-x[1])+(b if level>1 else 0)
    elif family == "predicate":
        oracle = lambda x: int((x[0]<threshold) != (x[1]<b)) if level>1 else int(x[0]<x[1])
    elif family == "piecewise":
        oracle = lambda x: a*x[0]+b if x[0]<threshold else c*x[0]-b
    else:
        # Relative position of a target in a finite 2D world. Prefer x-axis first.
        oracle = lambda x: 0 if x[0]<0 else 1 if x[0]>0 else 2 if x[1]<0 else 3
    # Draw independently from a wide domain, then split without replacement.
    # All examples stay inside the original integer contract.
    span = 32 + 4*level
    if width == 1:
        points = [(x,) for x in range(-span,span+1)]
        rng.shuffle(points)
        points = points[:48]
    else:
        points = set()
        if family=="navigation":
            # Include vertical-axis states, otherwise random sampling rarely
            # exposes both branches of a 2D navigation policy.
            while len(points)<12:
                y=rng.randint(-span,span)
                if y:
                    points.add((0,y))
        while len(points)<48:
            point = tuple(rng.randint(-span,span) for _ in range(width))
            if family != "navigation" or point != (0,0):
                points.add(point)
        points = sorted(points)
        rng.shuffle(points)
    cases = tuple(Case(x,oracle(x)) for x in points)
    name = f"{family}-{level}-{seed & ((1<<64)-1):016x}"
    return Task(family,level,seed,Goal(name,cases[:16],cases[16:32]),cases[32:])

@dataclass(frozen=True, slots=True)
class Curriculum:
    seed: int = 17
    generation: int = 0
    levels: tuple[int,...] = (1,)*len(FAMILIES)
    streaks: tuple[int,...] = (0,)*len(FAMILIES)

    def __post_init__(self):
        if type(self.seed) is not int or type(self.generation) is not int or self.generation<0:
            raise ValueError("invalid curriculum counter")
        if len(self.levels)!=len(FAMILIES) or len(self.streaks)!=len(FAMILIES):
            raise ValueError("invalid curriculum dimensions")
        if any(type(x) is not int or not 1<=x<=MAX_LEVEL for x in self.levels):
            raise ValueError("invalid level")
        if any(type(x) is not int or not 0<=x<=1 for x in self.streaks):
            raise ValueError("invalid mastery streak")

    def next_task(self):
        index = self.generation % len(FAMILIES)
        return make_task(FAMILIES[index],self.levels[index],
                         derive_seed(self.seed,"curriculum",self.generation))

    def advance(self, correct: int, total: int):
        if not 0<=correct<=total or total<=0:
            raise ValueError("invalid mastery result")
        i = self.generation % len(FAMILIES)
        levels,streaks = list(self.levels),list(self.streaks)
        if correct == total:
            streaks[i]+=1
            if streaks[i]>=2:
                levels[i]=min(MAX_LEVEL,levels[i]+1)
                streaks[i]=0
        else:
            streaks[i]=0
        return Curriculum(self.seed,self.generation+1,tuple(levels),tuple(streaks))

    def meta_tasks(self, count: int = 2):
        if not 1<=count<=len(FAMILIES):
            raise ValueError("invalid meta task count")
        return tuple(make_task(FAMILIES[(self.generation+i+1)%len(FAMILIES)],
                               self.levels[(self.generation+i+1)%len(FAMILIES)],
                               derive_seed(self.seed,"meta",self.generation*len(FAMILIES)+i))
                     for i in range(count))

    def audit_task(self):
        i = (self.generation+3)%len(FAMILIES)
        return make_task(FAMILIES[i],self.levels[i],derive_seed(self.seed,"audit",self.generation))

    def data(self):
        return {"seed":self.seed,"generation":self.generation,
                "levels":list(self.levels),"streaks":list(self.streaks)}

    @classmethod
    def from_data(cls,data):
        return cls(data["seed"],data["generation"],tuple(data["levels"]),tuple(data["streaks"]))

def navigation_rollout(solve, radius: int = 3):
    """External finite-world rollout from every nonterminal state."""
    if type(radius) is not int or not 1<=radius<=8:
        raise ValueError("invalid radius")
    points = tuple((x,y) for x in range(-radius,radius+1)
                   for y in range(-radius,radius+1) if (x,y)!=(0,0))
    outputs = solve(points)
    if len(outputs)!=len(points):
        raise ValueError("invalid policy output count")
    policy = dict(zip(points,outputs))
    moves = ((1,0),(-1,0),(0,1),(0,-1))
    successes = 0
    total_steps = 0
    for start in points:
        pos,seen,steps = start,set(),0
        while pos!=(0,0) and pos in policy and pos not in seen:
            seen.add(pos)
            action = policy[pos]
            if type(action) is not int or not 0<=action<4:
                break
            dx,dy = moves[action]
            pos = (pos[0]+dx,pos[1]+dy)
            steps+=1
        if pos==(0,0):
            successes+=1
            total_steps+=steps
    return {"successes":successes,"starts":len(points),"successful_steps":total_steps}
