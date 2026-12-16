"""External evidence, behavioral selection, and bounded execution accounting."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json

from ..pyrewrite.genome import Genome
from ..pyrewrite.runner import RunError
from .laws import canonical,validate_value,LawError

def distance(a,b):
    """Tree edit surrogate used only to break ties between exact scores."""
    if canonical(a)==canonical(b):
        return 0
    if type(a) is list and type(b) is list:
        return abs(len(a)-len(b))+sum(distance(x,y) for x,y in zip(a,b))
    if type(a) is dict and type(b) is dict:
        return len(a.keys()^b.keys())+sum(distance(a[k],b[k]) for k in a.keys()&b.keys())
    if type(a) in (int,float) and type(b) in (int,float):
        return 1+min(1000000,int(abs(a-b)*100))
    return 1

def seed_for(seed,namespace,generation,index=0):
    return int.from_bytes(hashlib.sha256(f"{seed}:{namespace}:{generation}:{index}".encode()).digest()[:8],"big")

class BudgetExhausted(RunError):
    pass

class Meter:
    """Hard count of isolated execution requests, independent of agent claims."""
    def __init__(self,runner,limit):
        if type(limit) is not int or limit<1:
            raise ValueError("positive execution quota required")
        self.runner=runner
        self.limit=limit
        self.used=0
        self.ceiling=limit

    @property
    def remaining(self): return max(0,min(self.limit,self.ceiling)-self.used)

    def call(self,kind,*args):
        if self.remaining<=0:
            raise BudgetExhausted("generation execution quota exhausted")
        self.used+=1
        return getattr(self.runner,kind)(*args)

    def solve(self,genome,inputs):
        inputs=tuple(inputs)
        raw=self.call("json_solve",genome,inputs)
        if len(raw)!=len(inputs):
            raise RunError("invalid answer count")
        return tuple(validate_value(v) for v in raw)

    def predict(self,genome,rows,*,repeat=True):
        inputs=tuple(x for x,_ in rows)
        a=self.solve(genome,inputs)
        if repeat:
            b=tuple(reversed(self.solve(genome,tuple(reversed(inputs)))))
            if tuple(map(canonical,a))!=tuple(map(canonical,b)):
                raise RunError("nondeterministic or order-dependent outputs")
        return tuple(map(canonical,a))

    def propose(self,genome,train,*,seed,budget,limit):
        context={"files":genome.data(),"goal":"current-task","train":[list(row) for row in train],
                 "search_budget":budget,"seed":seed}
        proposals=self.call("rewrite",genome,context)
        if type(proposals) is not tuple or len(proposals)>4 or any(type(g) is not Genome for g in proposals):
            raise RunError("invalid solver proposals")
        seen={genome.digest}
        result=[]
        for g in proposals[:limit]:
            if g.digest not in seen:
                seen.add(g.digest)
                result.append(g)
        return tuple(result)

@dataclass(frozen=True,slots=True)
class Evidence:
    genome: Genome
    signature: tuple[str,...]
    train_correct: int
    holdout_correct: int
    total: int
    holdout_mask: tuple[bool,...]
    structural_error: int = 0

    @property
    def key(self):
        return (self.holdout_correct,self.train_correct,-self.structural_error,-self.genome.byte_size,self.genome.digest)

    def data(self):
        return {"genome":self.genome.digest,"train":self.train_correct,"holdout":self.holdout_correct,
                "total":self.total,"structural_error":self.structural_error,"source_bytes":self.genome.byte_size}

def evaluate(meter,genome,train,holdout):
    rows=train+holdout
    signature=meter.predict(genome,rows)
    expected=tuple(canonical(y) for _,y in rows)
    correct=tuple(a==b for a,b in zip(signature,expected))
    n=len(train)
    error=sum(distance(json.loads(a),y) for a,(_,y) in zip(signature,rows))
    return Evidence(genome,signature[:n],sum(correct[:n]),sum(correct[n:]),len(holdout),correct[n:],error)

def audit(meter,genome,rows):
    predicted=meter.predict(genome,rows)
    return sum(a==canonical(y) for a,(_,y) in zip(predicted,rows))

def novelty(signature,others):
    if not others:
        return Fraction(1)
    return min(Fraction(sum(a!=b for a,b in zip(signature,o)),len(signature)) for o in others)

def select(scores,size):
    remaining=sorted({e.genome.digest:e for e in scores}.values(),key=lambda e:e.key,reverse=True)
    if not remaining:
        return ()
    result=[remaining.pop(0)]
    while remaining and len(result)<size:
        if len(result)%2:
            index=max(range(len(remaining)),key=lambda i:
                      (novelty(remaining[i].signature,[e.signature for e in result]),remaining[i].key))
        else:
            index=0
        result.append(remaining.pop(index))
    return tuple(result)

def adapt(meter,genome,train,holdout,external,*,seed,budget,limit):
    """Measure learning with fresh audit cases after selection."""
    try:
        initial=evaluate(meter,genome,train,holdout)
        before=audit(meter,genome,external)
        best=initial
        for g in meter.propose(genome,train,seed=seed,budget=budget,limit=limit):
            try:
                score=evaluate(meter,g,train,holdout)
            except (RunError,LawError):
                continue
            if (score.key[:4]>best.key[:4] and
                    all(not old or new for old,new in zip(initial.holdout_mask,score.holdout_mask))):
                best=score
        after=audit(meter,best.genome,external)
        return {"valid":True,"before":before,"after":after,"gain":after-before,"total":len(external)}
    except (RunError,LawError):
        return {"valid":False,"before":0,"after":0,"gain":0,"total":len(external)}

def paired_meta(meter,incumbent,challenger,splits,*,seed,budget,limit):
    a=adapt(meter,incumbent,*splits,seed=seed,budget=budget,limit=limit)
    b=adapt(meter,challenger,*splits,seed=seed,budget=budget,limit=limit)
    return {"incumbent":a,"challenger":b,
            "accepted":a["valid"] and b["valid"] and b["after"]>=a["after"] and b["gain"]>a["gain"]}
