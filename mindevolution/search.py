"""Bounded semantic beam search with genetic operators and diversity archive."""
from __future__ import annotations
from dataclasses import dataclass
import random
from .goals import Case, Score
from .program import ARITY, Expr, replace, subtrees

@dataclass(frozen=True, slots=True)
class SearchResult:
    program: Expr
    score: Score
    evaluations: int
    niches: int

def synthesize(cases: tuple[Case, ...], incumbent: Expr, *, budget: int = 5000,
               seed: int = 0, library: tuple[Expr, ...] = ()) -> SearchResult:
    if type(budget) is not int or not 32 <= budget <= 20_000:
        raise ValueError("budget must be 32..20000")
    if type(cases) is not tuple or not cases or any(type(c) is not Case for c in cases):
        raise ValueError("nonempty immutable case set required")
    width = len(cases[0].inputs)
    if any(len(c.inputs) != width for c in cases):
        raise ValueError("inconsistent input widths")
    if len({c.inputs for c in cases}) != len(cases):
        raise ValueError("duplicate training input")
    rng = random.Random(seed)
    seen: set[str] = set()
    semantics: dict[tuple[int, ...], Expr] = {}
    archive: dict[tuple[int, int], tuple[Score, Expr]] = {}
    ranked: list[tuple[Score, Expr]] = []
    best = incumbent
    best_score = Score(tuple(abs(incumbent.run(c.inputs)-c.expected) for c in cases), incumbent.size)
    evaluations = 0

    def offer(expr: Expr):
        nonlocal evaluations, best, best_score
        if evaluations >= budget:
            return
        try:
            expr.validate(width)
        except ValueError:
            return
        key = expr.canonical
        if key in seen:
            return
        seen.add(key)
        evaluations += 1
        outputs = tuple(expr._run(c.inputs) for c in cases)
        previous = semantics.get(outputs)
        if previous is not None and previous.size <= expr.size:
            return
        semantics[outputs] = expr
        score = Score(tuple(abs(y-c.expected) for y,c in zip(outputs,cases)),expr.size)
        if score.key > best_score.key:
            best, best_score = expr, score
        # A compact quality-diversity archive across size and output variability.
        niche = (min(7, expr.size//4), min(7, len(set(outputs))//3))
        if niche not in archive or score.key > archive[niche][0].key:
            archive[niche] = (score, expr)
        ranked.append((score,expr))
        ranked.sort(key=lambda pair: (pair[0].key,pair[1].canonical), reverse=True)
        del ranked[64:]

    terminals = tuple([Expr("x", value=i) for i in range(width)] +
                      [Expr("c", value=i) for i in (0,1,-1,2,-2,3,4,5,10)])
    offer(incumbent)
    for t in terminals + library:
        offer(t)
    unary = ("neg", "abs")
    binary = ("add","sub","mul","min","max","lt","eq","div","mod")
    # Enumerate small expressions before stochastic search.
    for a in terminals:
        for op in unary:
            offer(Expr(op,(a,)))
        for b in terminals:
            for op in binary:
                offer(Expr(op,(a,b)))
    # Predicate composition is useful when the task has Boolean outputs.
    if all(c.expected in (0, 1) for c in cases):
        zero = Expr("c",value=0)
        one = Expr("c",value=1)
        predicates = []
        for i in range(width):
            x = Expr("x",value=i)
            predicates.extend((Expr("lt",(x,zero)),Expr("lt",(zero,x)),
                               Expr("eq",(x,zero)),Expr("eq",(x,one))))
        for i,a in enumerate(predicates):
            for b in predicates[i:]:
                for op in ("xor","and","or"):
                    if evaluations >= budget or best_score.correct == len(cases):
                        break
                    offer(Expr(op,(a,b)))
                if evaluations >= budget or best_score.correct == len(cases):
                    break
            if evaluations >= budget or best_score.correct == len(cases):
                break
    # Reserve part of the budget for genetic exploration on unresolved tasks.
    beam_budget = max(evaluations, int(budget * 0.85))
    # Compose promising programs with terminals and other elites.
    for _ in range(3):
        pool = tuple(dict.fromkeys([e for _,e in ranked[:16]] + list(terminals)))
        for a in pool:
            if evaluations >= beam_budget or best_score.correct == len(cases):
                break
            for op in unary:
                offer(Expr(op,(a,)))
            for b in pool:
                for op in binary:
                    offer(Expr(op,(a,b)))
                if evaluations >= beam_budget:
                    break
        if evaluations >= beam_budget or best_score.correct == len(cases):
            break
    attempts = 0
    while evaluations < budget and attempts < budget*4 and best_score.correct != len(cases):
        attempts += 1
        pool = [e for _,e in ranked[:24]] + [e for _,e in archive.values()] + list(terminals)
        a,b = rng.choice(pool),rng.choice(pool)
        mode = rng.randrange(4)
        if mode == 0:
            op = rng.choice(tuple(ARITY))
            candidate = Expr(op,tuple(rng.choice(pool) for _ in range(ARITY[op])))
        elif mode == 1:
            path,_ = rng.choice(list(subtrees(a)))
            _,donor = rng.choice(list(subtrees(b)))
            candidate = replace(a,path,donor)
        elif mode == 2:
            path,node = rng.choice(list(subtrees(a)))
            choices = [op for op,n in ARITY.items() if n == len(node.args)]
            mutant = Expr(rng.choice(choices),node.args) if choices else rng.choice(terminals)
            candidate = replace(a,path,mutant)
        else:
            candidate = Expr("if",(a,b,rng.choice(pool)))
        offer(candidate)
    return SearchResult(best,best_score,evaluations,len(archive))
