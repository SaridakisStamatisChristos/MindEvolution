"""Deterministic finite search over immutable typed expressions.

Training builds the candidate bank; selection sees only a disjoint holdout.
An external audit is deliberately not part of the synthesis API.
"""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass
import json
from itertools import combinations
from .arithmetic import polynomial
from .expression import Expr, ExpressionError, checked, canonical

_INVALID=object()
UNARY=("sum","length","minimum","maximum","reverse","sort","squares","positive",
       "abs","neg","path_graph","game")

@dataclass(frozen=True,slots=True)
class Config:
    budget: int=5000
    max_features: int=128
    max_path: int=8
    composition: bool=True
    polynomial_degree: int=3

    def __post_init__(self):
        if type(self.budget) is not int or not 32<=self.budget<=20000:
            raise ValueError("budget must be 32..20000 distinct training evaluations")
        if type(self.max_features) is not int or not 8<=self.max_features<=256:
            raise ValueError("feature limit must be 8..256")
        if type(self.max_path) is not int or not 0<=self.max_path<=8:
            raise ValueError("path depth must be 0..8")
        if type(self.composition) is not bool:
            raise ValueError("composition must be Boolean")
        if type(self.polynomial_degree) is not int or not 1<=self.polynomial_degree<=3:
            raise ValueError("degree must be 1..3")

def rows_of(rows):
    if not isinstance(rows,(list,tuple)) or not 1<=len(rows)<=128:
        raise ValueError("1..128 examples required")
    result=[]
    seen=set()
    for row in rows:
        if not isinstance(row,(list,tuple)) or len(row)!=2:
            raise ValueError("expected input/output pair")
        x,y=(json.loads(canonical(checked(v))) for v in row)
        key=canonical(x)
        if key in seen: raise ValueError("duplicate input")
        seen.add(key)
        result.append((x,y))
    return tuple(result)

def assess(expr,rows):
    rows=rows_of(rows)
    correct=invalid=0
    observations=[]
    for x,y in rows:
        try:
            a=expr.run(x)
            ok=canonical(a)==canonical(y)
            correct+=ok
            observations.append({"observed":a,"correct":ok})
        except (ExpressionError,ValueError,TypeError,ArithmeticError) as exc:
            invalid+=1
            observations.append({"invalid":True,"correct":False,"reason":str(exc)[:160]})
    return {"correct":correct,"total":len(rows),"invalid":invalid,"observations":observations}

@dataclass(frozen=True,slots=True)
class Result:
    program: Expr
    training: dict
    selection: dict
    evaluations: int
    invalid_candidates: int
    behavioral_signatures: int
    selection_candidates: int
    fits: int

    def data(self):
        return {"program":self.program.data(),"source":self.program.digest,
                "nodes":self.program.size,"cost":self.program.cost,
                "train":self.training,"holdout":self.selection,
                "evaluations":self.evaluations,"invalid_candidates":self.invalid_candidates,
                "behavioral_signatures":self.behavioral_signatures,
                "selection_candidates":self.selection_candidates,"polynomial_fits":self.fits}

class Search:
    def __init__(self,train,config):
        self.x=tuple(x for x,_ in train)
        self.cfg=config
        self.cache={}
        self.signatures=set()
        self.invalid=0
        self.fits=0
        self.features=[]
        self.direct=[]
        self.memo={}
        self.subproblems=0

    def vector(self,e):
        if e in self.cache: return self.cache[e]
        if len(self.cache)>=self.cfg.budget: return _INVALID
        try:
            vals=tuple(e.run(x) for x in self.x)
        except (ExpressionError,ValueError,TypeError,ArithmeticError):
            vals=_INVALID
            self.invalid+=1
        self.cache[e]=vals
        if vals is not _INVALID:
            self.signatures.add(tuple(map(canonical,vals)))
        return vals

    def paths(self):
        # Breadth-first common structure. Each path is valid for every
        # training sample; missing paths at prediction remain explicit errors.
        queue=deque([((),self.x)])
        result=[]
        while queue and len(result)<self.cfg.max_features:
            keys,values=queue.popleft()
            result.append(Expr.path(*keys))
            if len(keys)>=self.cfg.max_path: continue
            if all(type(v) is dict for v in values):
                common=set.intersection(*(set(v) for v in values))
                children=sorted(common)
            elif all(type(v) is list for v in values):
                children=range(min(16,min(map(len,values))))
            else:
                continue
            for key in children:
                if len(result)+len(queue)>=self.cfg.max_features: break
                queue.append((keys+(key,),tuple(v[key] for v in values)))
        return result

    def make_features(self):
        self.direct=self.paths()
        # Prefer direct paths and general sequence operations before pairwise
        # arithmetic, so large nested records cannot starve the root primitives.
        seen=set()
        def add(e):
            if e in seen or len(self.features)>=self.cfg.max_features: return
            seen.add(e)
            if self.vector(e) is not _INVALID: self.features.append(e)
        for e in self.direct: add(e)
        for op in UNARY:
            for e in self.direct: add(Expr(op,(e,)))
        ints=[e for e in self.direct if self.vector(e) is not _INVALID and all(type(v) is int for v in self.vector(e))]
        # Distance and joint arithmetic features, ordered deterministically.
        for a,b in combinations(ints[:12],2):
            for e in (Expr("abs",(Expr("sub",(a,b)),)),Expr("add",(a,b)),
                      Expr("sub",(a,b)),Expr("sub",(b,a)),Expr("mul",(a,b))):
                add(e)
        return self.features

    def fit_poly(self,e,values,targets,degree):
        if self.fits>=4*self.cfg.budget: return None
        self.fits+=1
        c=polynomial(zip(values,targets),degree)
        if c is None: return None
        return Expr.constant(c[0]) if len(c)==1 else Expr("poly",(e,),c)

    def candidates(self,targets,depth=0):
        target=tuple(map(canonical,targets))
        key=(target,depth)
        if key in self.memo: return self.memo[key]
        if self.subproblems>=128 or len(self.cache)>=self.cfg.budget:
            return (Expr.constant(None),)
        self.subproblems+=1
        ranked={}
        def offer(e):
            try:
                vals=self.vector(e)
                if vals is _INVALID: return
                sig=tuple(map(canonical,vals))
                hits=sum(a==b for a,b in zip(sig,target))
                # Retain up to two syntactically distinct hypotheses per
                # behavior to expose some ambiguity to holdout selection.
                prior=ranked.get(sig,[])
                if e in prior: return
                prior=sorted(prior+[e],key=lambda q:(q.cost,q.digest))[:2]
                ranked[sig]=prior
            except (ExpressionError,ValueError,TypeError,ArithmeticError):
                return
        def top():
            pairs=[(sum(a==b for a,b in zip(sig,target)),e) for sig,es in ranked.items() for e in es]
            return sorted(pairs,key=lambda p:(-p[0],p[1].cost,p[1].digest))[:16]
        def exact():
            return any(sig==target for sig in ranked)
        offer(Expr.constant(None))
        counts=Counter(target)
        for s in sorted(counts,key=lambda s:(-counts[s],s))[:4]:
            offer(Expr.constant(json.loads(s)))
        for e in self.features: offer(e)
        if all(type(y) is int for y in targets):
            for e in self.features:
                values=self.vector(e)
                if values is _INVALID or any(type(v) is not int for v in values): continue
                for degree in range(1,self.cfg.polynomial_degree+1):
                    fitted=self.fit_poly(e,values,targets,degree)
                    if fitted is not None:
                        offer(fitted)
                        break
        # Recursive output constructor: each child is synthesized on the
        # same training examples. No holdout data enters this process.
        if self.cfg.composition and depth<4 and not exact():
            if all(type(y) is list and len(y)==len(targets[0]) for y in targets) and len(targets[0])<=16:
                columns=[tuple(y[i] for y in targets) for i in range(len(targets[0]))]
                constructor=lambda args:Expr("list",args)
            elif all(type(y) is dict and set(y)==set(targets[0]) for y in targets) and len(targets[0])<=16:
                keys=tuple(sorted(targets[0]))
                columns=[tuple(y[k] for y in targets) for k in keys]
                constructor=lambda args:Expr("record",args,keys)
            else:
                columns=None
            if columns is not None:
                pools=[self.candidates(col,depth+1) for col in columns]
                if all(pools):
                    choices=tuple(p[0] for p in pools)
                    try:
                        offer(constructor(choices))
                        for i,p in enumerate(pools):
                            if len(p)>1:
                                offer(constructor(choices[:i]+(p[1],)+choices[i+1:]))
                    except ExpressionError:
                        pass
        # Threshold Boolean and XOR candidates. Candidate masks use only
        # observed training values. Search includes threshold ambiguity.
        if not exact() and (all(type(y) is bool for y in targets) or all(type(y) is int and y in (0,1) for y in targets)):
            desired=tuple(bool(y) for y in targets)
            as_int=type(targets[0]) is int
            masks={}
            def adapt(e): return Expr("boolint",(e,)) if as_int else e
            for e in self.direct[:12]:
                vals=self.vector(e)
                if vals is _INVALID or any(type(v) is not int for v in vals): continue
                points=sorted(set(vals))
                for a,b in zip(points,points[1:]):
                    if len(self.cache)>=self.cfg.budget: break
                    # Midpoint plus observed-boundary alternatives.
                    for t in sorted({a+1,(a+b+1)//2,b} | ({0} if a<0<=b else set()),key=lambda t:(abs(t),t)):
                        cond=Expr("lt",(e,Expr.constant(t)))
                        v=self.vector(cond)
                        if v is _INVALID: continue
                        for mask,c in ((v,cond),(tuple(not z for z in v),Expr("not",(cond,)))):
                            offer(adapt(c))
                            old=masks.get(mask)
                            # Prefer the simplest threshold magnitude among
                            # hypotheses indistinguishable on training data.
                            def order(q):
                                node=q.args[0] if q.op=="not" else q
                                return (q.size,abs(json.loads(node.args[1].params[0])),q.cost,q.digest)
                            if old is None or order(c)<order(old): masks[mask]=c
            for mask,e in sorted(masks.items(),key=lambda item:(item[1].cost,item[1].digest)):
                other=masks.get(tuple(a!=b for a,b in zip(mask,desired)))
                if other is not None: offer(adapt(Expr("xor",(e,other))))
        # Piecewise affine fitting. At least two distinct observations on
        # both sides; no unconstrained single-point branches.
        if not exact() and all(type(y) is int for y in targets):
            for e in self.direct[:8]:
                vals=self.vector(e)
                if vals is _INVALID or any(type(v) is not int for v in vals): continue
                points=sorted(set(vals))
                for a,b in zip(points,points[1:]):
                    for t in sorted({a+1,(a+b+1)//2,b} | ({0} if a<0<=b else set())):
                        left=[(x,y) for x,y in zip(vals,targets) if x<t]
                        right=[(x,y) for x,y in zip(vals,targets) if x>=t]
                        if self.fits+2>4*self.cfg.budget or len(self.cache)>=self.cfg.budget: break
                        self.fits+=2
                        p,q=polynomial(left,1),polynomial(right,1)
                        if p is None or q is None: continue
                        offer(Expr("if",(Expr("lt",(e,Expr.constant(t))),
                                         Expr("poly",(e,),p),Expr("poly",(e,),q))))
        result=tuple(e for _,e in top())
        self.memo[key]=result
        return result

def synthesize(train,holdout,config=Config()):
    train,holdout=rows_of(train),rows_of(holdout)
    if {canonical(x) for x,_ in train}&{canonical(x) for x,_ in holdout}:
        raise ValueError("training and holdout inputs overlap")
    if type(config) is not Config: raise ValueError("invalid configuration")
    search=Search(train,config)
    # Reserve fallback before feature enumeration exhausts the budget.
    fallback=Expr.constant(None)
    search.vector(fallback)
    search.make_features()
    candidates=search.candidates(tuple(y for _,y in train)) or (fallback,)
    # Holdout chooses only from the finite bank generated on training.
    # No repeated search after holdout feedback.
    evidence=[]
    for e in candidates:
        tr,ho=assess(e,train),assess(e,holdout)
        evidence.append((e,tr,ho))
    e,tr,ho=min(evidence,key=lambda v:(-v[2]["correct"],v[2]["invalid"],-v[1]["correct"],v[0].cost,v[0].digest))
    return Result(e,tr,ho,len(search.cache),search.invalid,len(search.signatures),len(candidates),search.fits)
