"""Externally specified tasks and disjoint search/qualification evidence."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
import random
import re
from .program import Expr, integer

MAX_CASES = 256

@dataclass(frozen=True, slots=True)
class Case:
    inputs: tuple[int, ...]
    expected: int
    def __post_init__(self):
        if type(self.inputs) is not tuple or not 1 <= len(self.inputs) <= 8:
            raise ValueError("invalid input vector")
        for value in (*self.inputs, self.expected):
            integer(value)

@dataclass(frozen=True, slots=True)
class Goal:
    name: str
    train: tuple[Case, ...]
    holdout: tuple[Case, ...]
    def __post_init__(self):
        if not isinstance(self.name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", self.name):
            raise ValueError("invalid goal name")
        if type(self.train) is not tuple or type(self.holdout) is not tuple:
            raise ValueError("immutable splits required")
        if not 1 <= len(self.train) <= MAX_CASES or not 1 <= len(self.holdout) <= MAX_CASES:
            raise ValueError("invalid split size")
        cases = self.train + self.holdout
        if any(type(c) is not Case for c in cases):
            raise ValueError("invalid case")
        if len({c.inputs for c in cases}) != len(cases):
            raise ValueError("duplicate or leaking examples")
        if any(len(c.inputs) != self.width for c in cases):
            raise ValueError("inconsistent input width")

    @property
    def width(self):
        return len(self.train[0].inputs)

    @property
    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.data(), sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def data(self):
        def encode(cases):
            return [[list(c.inputs), c.expected] for c in cases]
        return {"name": self.name, "train": encode(self.train), "holdout": encode(self.holdout)}

    @classmethod
    def from_data(cls, data):
        if type(data) is not dict or set(data) != {"name", "train", "holdout"}:
            raise ValueError("invalid goal schema")
        def decode(rows):
            if type(rows) is not list or not 1 <= len(rows) <= MAX_CASES:
                raise ValueError("invalid split")
            if any(type(r) is not list or len(r) != 2 or type(r[0]) is not list for r in rows):
                raise ValueError("invalid example")
            return tuple(Case(tuple(r[0]), r[1]) for r in rows)
        return cls(data["name"], decode(data["train"]), decode(data["holdout"]))

@dataclass(frozen=True, slots=True)
class Score:
    errors: tuple[int, ...]
    size: int
    @property
    def correct(self):
        return sum(e == 0 for e in self.errors)
    @property
    def key(self):
        return (self.correct, -sum(self.errors), -self.size)
    def data(self):
        return {"correct": self.correct, "total": len(self.errors),
                "absolute_error": sum(self.errors), "nodes": self.size}

def evaluate(expr: Expr, cases: tuple[Case, ...]) -> Score:
    expr.validate(len(cases[0].inputs))
    return Score(tuple(abs(expr._run(c.inputs) - c.expected) for c in cases), expr.size)

def qualifies(old: Expr, new: Expr, goal: Goal) -> bool:
    # No individual regression on either split; strict fitness improvement overall.
    for cases in (goal.train, goal.holdout):
        a, b = evaluate(old, cases), evaluate(new, cases)
        if any(y > x for x, y in zip(a.errors, b.errors)):
            return False
    a, b = evaluate(old, goal.train + goal.holdout), evaluate(new, goal.train + goal.holdout)
    return b.key > a.key

def demo_goals(seed: int = 17) -> tuple[Goal, ...]:
    rng = random.Random(seed)
    definitions = (
        ("affine", 1, lambda x: 2*x[0]+1),
        ("distance", 2, lambda x: abs(x[0]-x[1])),
        ("maximum", 2, lambda x: max(x)),
        ("quadratic", 1, lambda x: x[0]*x[0]+x[0]),
        ("xor_sign", 2, lambda x: int((x[0]<0) != (x[1]<0))),
    )
    goals = []
    for name, width, oracle in definitions:
        points = set()
        while len(points) < 40:
            points.add(tuple(rng.randint(-30, 30) for _ in range(width)))
        values = sorted(points)
        rng.shuffle(values)
        cases = tuple(Case(x, oracle(x)) for x in values)
        goals.append(Goal(name, cases[:24], cases[24:]))
    return tuple(goals)
