"""Immutable operator-approved task groups and a shared qualification suite."""
from __future__ import annotations

from dataclasses import dataclass
import re
import json

from ..ecosystem.laws import canonical, digest
from ..wholeapp.contracts import Suite
from ..programmable.world import ApprovedWorld, build_suite

@dataclass(frozen=True, slots=True)
class Bank:
    groups: tuple[tuple[str, Suite], ...]

    def __post_init__(self):
        if type(self.groups) is not tuple or not 1 <= len(self.groups) <= 16:
            raise ValueError("bank requires 1..16 named groups")
        if tuple(sorted(self.groups,key=lambda item:item[0]))!=self.groups:
            raise ValueError("bank groups must be in canonical name order")
        names = set()
        for name, suite in self.groups:
            if type(name) is not str or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name):
                raise ValueError("invalid group name")
            if name in names or type(suite) is not Suite:
                raise ValueError("duplicate or invalid group")
            names.add(name)
        # Reuse the external suite's cross-split duplicate checks across ALL
        # groups, including cases with different expected answers.
        self.combined()

    def combined(self):
        return Suite(*(tuple(e for _, s in self.groups for e in getattr(s, split))
                       for split in ("train", "holdout", "audit")))

    def data(self):
        return {name: suite.data() for name, suite in self.groups}

    @property
    def identity(self):
        # The group order determines combined-suite order. Preserve it in the ID.
        return digest([[name, suite.data()] for name, suite in self.groups])

    @classmethod
    def from_data(cls, data):
        if type(data) is not dict:
            raise ValueError("expected named task groups")
        return cls(tuple((name, Suite.from_data(suite)) for name, suite in sorted(data.items())))

def world_group(runner, world: ApprovedWorld, *, seed=17, samples=4, operation="compute", field="values"):
    """Build an episode group from an operator-approved Python reference.

    This is an explicit adapter: the application must implement the specified
    event convention. Neither the reference nor the hidden answers are shared
    with the mutable application's proposal generator.
    """
    if any(type(s) is not str or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", s)
           for s in (operation,field)) or field == "op":
        raise ValueError("invalid event adapter")
    evidence = build_suite(runner, world, seed=seed, count=samples)
    rows = {}
    for dest, source in (("train","train"), ("holdout","holdout"), ("audit","audit")):
        rows[dest] = [{"events":[{"op":operation,field:json.loads(x)}],
                       "expected":[json.loads(y)]} for x,y in getattr(evidence,source)]
    return Suite.from_data(rows)

def demo_bank():
    from ..wholeapp.bootstrap import demo_suite
    # Keep examples disjoint across the two groups. The second group adds
    # more difficult signed inputs, legacy state and interleaved operations.
    first = demo_suite()
    second = Suite.from_data({
        "train":[{"events":[{"op":"compute","values":[5,-8,17,3]},
                            {"op":"put","key":"zeta","value":-4},
                            {"op":"get","key":"zeta"}],
                  "expected":[17,True,-4]}],
        "holdout":[{"events":[{"op":"compute","values":[-50,-4,11]},
                              {"op":"get","key":"missing"}],"expected":[-43,None]}],
        "audit":[{"state":{"items":{"saved":{"x":-3}}},"events":[
                    {"op":"get","key":"saved"},{"op":"compute","values":[91,-20,4,0]}],
                  "expected":[{"x":-3},75]}]})
    return Bank.from_data({"memory-arithmetic":first.data(),"signed-arithmetic":second.data()})
