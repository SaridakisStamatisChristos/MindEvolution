"""Untrusted teacher source proposals, evaluated by trusted world laws."""
from dataclasses import dataclass
from fractions import Fraction

from ..pyrewrite.genome import Genome
from ..pyrewrite.runner import RunError
from .laws import Challenge,LawError,canonical
from .evaluation import seed_for

@dataclass(frozen=True,slots=True)
class Teacher:
    genome: Genome
    credit: int = 0
    age: int = 0

    def data(self):
        return {"genome":self.genome.data(),"credit":self.credit,"age":self.age}

    @classmethod
    def from_data(cls,data):
        if type(data["credit"]) is not int or type(data["age"]) is not int or data["age"]<0:
            raise ValueError("invalid teacher history")
        return cls(Genome.from_data(data["genome"]),data["credit"],data["age"])

def invent(meter,teacher,worlds,*,seed,limit):
    context={"files":teacher.genome.data(),"worlds":[w.data() for w in worlds],
             "seed":seed,"proposal_limit":limit}
    raw=meter.call("invent",teacher.genome,context)
    if type(raw) is not dict or set(raw)!={"challenges","offspring"}:
        raise RunError("invalid teacher response")
    challenges,offspring=raw["challenges"],raw["offspring"]
    if type(challenges) is not list or type(offspring) is not list or len(challenges)>8 or len(offspring)>4:
        raise RunError("teacher response exceeds proposal limit")
    valid=[]
    children=[]
    rejected=0
    for data in challenges[:limit]:
        try:
            valid.append(Challenge.from_data(data))
        except (ValueError,TypeError,RecursionError):
            rejected+=1
    for data in offspring[:limit]:
        try:
            g=Genome.from_data(data)
            if g.digest!=teacher.genome.digest:
                children.append(Teacher(g))
        except (ValueError,TypeError,UnicodeError):
            rejected+=1
    return valid,children,rejected

def choose_teachers(parents,children,capacity,rewarded=None,reward=0):
    updated=[Teacher(p.genome,p.credit+(reward if p.genome.digest==rewarded else 0),p.age+1)
             for p in parents]
    ranked=sorted(updated,key=lambda p:(p.credit,-p.age,p.genome.digest),reverse=True)
    parent_ids={t.genome.digest for t in parents}
    fresh=sorted((t for t in children if t.genome.digest not in parent_ids),key=lambda t:t.genome.digest)
    result=[]
    # Preserve the best experienced teacher, then reserve exploration slots.
    order=([ranked[0]] if ranked else [])+fresh+ranked[1:]
    seen=set()
    for t in order:
        if t.genome.digest not in seen:
            seen.add(t.genome.digest)
            result.append(t)
        if len(result)>=capacity: break
    return tuple(result)
