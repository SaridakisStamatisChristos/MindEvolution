"""External episode and state contracts; all candidate responses are untrusted."""
from __future__ import annotations

from dataclasses import dataclass
import json

from ..ecosystem.laws import canonical, digest, validate_value
from ..pyrewrite.runner import RunError

@dataclass(frozen=True,slots=True)
class Episode:
    encoding: str
    @classmethod
    def from_data(cls,data):
        if type(data) is not dict or set(data) not in ({"events","expected"},{"state","events","expected"}):
            raise ValueError("episode requires events and expected outputs; optional legacy state")
        validate_value(data)
        if type(data["events"]) is not list or type(data["expected"]) is not list:
            raise ValueError("invalid episode arrays")
        if not 1<=len(data["events"])<=32 or len(data["events"])!=len(data["expected"]):
            raise ValueError("invalid episode length")
        return cls(canonical(data))
    def __post_init__(self):
        if type(self.encoding) is not str:
            raise ValueError("invalid episode encoding")
        raw=json.loads(self.encoding)
        validate_value(raw)
        if canonical(raw)!=self.encoding or type(raw) is not dict or set(raw) not in ({"events","expected"},{"state","events","expected"}):
            raise ValueError("invalid episode")
        if type(raw["events"]) is not list or type(raw["expected"]) is not list or not 1<=len(raw["events"])<=32 or len(raw["events"])!=len(raw["expected"]):
            raise ValueError("invalid episode length")
    def data(self):
        return json.loads(self.encoding)
    def request(self):
        raw=self.data()
        request={"mode":"migrate" if "state" in raw else "reset","events":raw["events"]}
        if "state" in raw:
            request["state"]=raw["state"]
        return request

@dataclass(frozen=True,slots=True)
class Suite:
    train: tuple[Episode,...]
    holdout: tuple[Episode,...]
    audit: tuple[Episode,...]
    def __post_init__(self):
        all_episodes=[]
        for split in (self.train,self.holdout,self.audit):
            if type(split) is not tuple or not 1<=len(split)<=16 or any(type(e) is not Episode for e in split):
                raise ValueError("each split requires 1..16 episodes")
            all_episodes.extend(split)
        keys=[canonical(e.request()) for e in all_episodes]
        if len(set(keys))!=len(keys):
            raise ValueError("duplicate or leaking episode inputs")
    @classmethod
    def from_data(cls,data):
        if type(data) is not dict or set(data)!={"train","holdout","audit"}:
            raise ValueError("suite must contain three splits")
        if any(type(data[k]) is not list for k in data):
            raise ValueError("invalid suite")
        return cls(*(tuple(Episode.from_data(e) for e in data[k]) for k in ("train","holdout","audit")))
    def data(self):
        return {k:[e.data() for e in getattr(self,k)] for k in ("train","holdout","audit")}
    @property
    def identity(self):
        return digest(self.data())

def episode(runner,genome,request):
    raw=runner.app_episode(genome,request)
    if type(raw) is not dict or set(raw)!={"state","outputs"} or type(raw["outputs"]) is not list:
        raise RunError("invalid application response")
    if len(raw["outputs"])!=len(request["events"]):
        raise RunError("invalid event output count")
    return validate_value(raw)

def stable_episode(runner,genome,request):
    encoded=canonical(validate_value(request))
    a=json.loads(canonical(episode(runner,genome,json.loads(encoded))))
    b=episode(runner,genome,json.loads(encoded))
    if canonical(a)!=canonical(b):
        raise RunError("application state or output is nondeterministic")
    return a

@dataclass(frozen=True,slots=True)
class Score:
    train: tuple[bool,...]
    holdout: tuple[bool,...]
    audit: tuple[bool,...]
    @property
    def mask(self):
        return self.train+self.holdout+self.audit
    def data(self):
        return {k:{"correct":sum(getattr(self,k)),"total":len(getattr(self,k))}
                for k in ("train","holdout","audit")}
    def no_regression(self,old):
        return (all(len(getattr(self,k))==len(getattr(old,k)) for k in ("train","holdout","audit"))
                and all(not a or b for a,b in zip(old.mask,self.mask)))

def qualify(runner,genome,suite):
    def split(episodes):
        mask=[]
        for case in episodes:
            response=stable_episode(runner,genome,case.request())
            expected=case.data()["expected"]
            mask.extend(canonical(a)==canonical(b) for a,b in zip(response["outputs"],expected))
        return tuple(mask)
    return Score(split(suite.train),split(suite.holdout),split(suite.audit))
