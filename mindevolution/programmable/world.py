"""Separate, operator-approved reference programs and solver assessment.

Reference programs are never admitted by an evolving organism. Both reference
and candidate execute through the isolated runner; all scoring stays on host.
"""
from __future__ import annotations

from dataclasses import dataclass
import json

from ..ecosystem.laws import canonical, digest, validate_value
from ..pyrewrite.genome import Genome
from ..pyrewrite.runner import RunError

def checked(values, count):
    if type(values) is not tuple or len(values) != count:
        raise RunError("unexpected result count")
    return tuple(canonical(validate_value(x)) for x in values)

@dataclass(frozen=True, slots=True)
class ApprovedWorld:
    reference: Genome
    fixtures: tuple[tuple[str, str], ...]

    def __post_init__(self):
        if type(self.reference) is not Genome or type(self.fixtures) is not tuple or not 1 <= len(self.fixtures) <= 96:
            raise ValueError("a reference and operator-provided fixtures are required")
        seen=set()
        for row in self.fixtures:
            if type(row) is not tuple or len(row)!=2:
                raise ValueError("invalid fixture")
            for item in row:
                if type(item) is not str or canonical(validate_value(json.loads(item)))!=item:
                    raise ValueError("fixture must be canonical")
            if row[0] in seen:
                raise ValueError("duplicate fixture input")
            seen.add(row[0])

    @classmethod
    def from_data(cls,data):
        if type(data) is not dict or set(data)!={"reference","fixtures"}:
            raise ValueError("world requires reference and fixtures")
        rows=data["fixtures"]
        if type(rows) is not list or not 1<=len(rows)<=96:
            raise ValueError("invalid fixture count")
        if any(type(r) is not list or len(r)!=2 for r in rows):
            raise ValueError("invalid fixture row")
        return cls(Genome.from_data(data["reference"]),
                   tuple((canonical(validate_value(x)),canonical(validate_value(y))) for x,y in rows))

    @property
    def identity(self):
        return digest({"reference":self.reference.digest,"fixtures":self.fixtures})

@dataclass(frozen=True,slots=True)
class EvaluationSuite:
    world_id: str
    runtime: str
    train: tuple[tuple[str,str],...]
    holdout: tuple[tuple[str,str],...]
    audit: tuple[tuple[str,str],...]

    def __post_init__(self):
        if type(self.world_id) is not str or not self.world_id or type(self.runtime) is not str or not self.runtime:
            raise ValueError("invalid suite identity")
        seen=set()
        for split in (self.train,self.holdout,self.audit):
            if type(split) is not tuple or not 1<=len(split)<=32:
                raise ValueError("invalid immutable split")
            for row in split:
                if type(row) is not tuple or len(row)!=2:
                    raise ValueError("invalid suite row")
                for item in row:
                    if type(item) is not str or canonical(validate_value(json.loads(item)))!=item:
                        raise ValueError("noncanonical suite row")
                if row[0] in seen:
                    raise ValueError("duplicate or leaking suite input")
                seen.add(row[0])

    @property
    def identity(self):
        return digest({"world":self.world_id,"runtime":self.runtime,
                       "train":self.train,"holdout":self.holdout,"audit":self.audit})

def reference_answers(runner,reference,inputs):
    # Reversed batches run in separate containers. The oracle never receives
    # candidate source or outputs, and candidates never see reference source.
    first=checked(runner.world_answer(reference,inputs),len(inputs))
    second=tuple(reversed(checked(runner.world_answer(reference,tuple(reversed(inputs))),len(inputs))))
    if first!=second:
        raise RunError("reference answers are unstable or order dependent")
    return first

def build_suite(runner,world:ApprovedWorld,*,seed=17,count=16):
    if type(seed) is not int or type(count) is not int or not 2<=count<=32:
        raise ValueError("sample count per split must be 2..32")
    image=runner.image_identity()
    fixtures=world.fixtures
    inputs=tuple(json.loads(x) for x,_ in fixtures)
    if reference_answers(runner,world.reference,inputs)!=tuple(y for _,y in fixtures):
        raise RunError("reference disagrees with operator fixtures")
    n=count*3
    first=checked(runner.world_sample(world.reference,seed,n),n)
    second=checked(runner.world_sample(world.reference,seed,n),n)
    if first!=second:
        raise RunError("reference sampler is nondeterministic")
    if len(set(first))!=n or set(first)&{x for x,_ in fixtures}:
        raise RunError("sample inputs must be unique and disjoint from fixtures")
    expected=reference_answers(runner,world.reference,tuple(json.loads(x) for x in first))
    rows=tuple(zip(first,expected))
    return EvaluationSuite(world.identity,image,rows[:count],rows[count:2*count],rows[2*count:])

def assess(runner,genome:Genome,suite:EvaluationSuite):
    if runner.image_identity()!=suite.runtime:
        raise RunError("runtime identity differs from reference qualification")
    def score(rows):
        inputs=tuple(json.loads(x) for x,_ in rows)
        a=checked(runner.json_solve(genome,inputs),len(inputs))
        b=tuple(reversed(checked(runner.json_solve(genome,tuple(reversed(inputs))),len(inputs))))
        if a!=b:
            raise RunError("candidate outputs are unstable or order dependent")
        return {"correct":sum(v==y for v,(_,y) in zip(a,rows)),"total":len(rows)}
    return {"world":suite.world_id,"suite":suite.identity,"runtime":suite.runtime,
            "candidate":genome.digest,"train":score(suite.train),
            "holdout":score(suite.holdout),"audit":score(suite.audit)}
