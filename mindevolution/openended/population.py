"""Selection, behavioral novelty and cumulative source knowledge."""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

from ..pyrewrite.genome import Genome
from ..program import integer
from ..pyrewrite.runner import RunError

@dataclass(frozen=True, slots=True)
class Evaluation:
    genome: Genome
    train: tuple[int,...]
    holdout: tuple[int,...]
    train_errors: tuple[int,...]
    holdout_errors: tuple[int,...]

    @property
    def key(self):
        return (sum(e==0 for e in self.holdout_errors),
                -sum(self.holdout_errors),
                sum(e==0 for e in self.train_errors),
                -sum(self.train_errors),-self.genome.byte_size)

    def no_regression(self, old):
        return (len(self.train_errors)==len(old.train_errors) and
                len(self.holdout_errors)==len(old.holdout_errors) and
                all(b<=a for a,b in zip(old.train_errors+old.holdout_errors,
                                       self.train_errors+self.holdout_errors)))

    def data(self):
        def stats(errors):
            return {"correct":sum(e==0 for e in errors),"total":len(errors),"absolute_error":sum(errors)}
        return {"digest":self.genome.digest,"train":stats(self.train_errors),
                "holdout":stats(self.holdout_errors),"source_bytes":self.genome.byte_size}

def checked_solve(runner,genome,inputs):
    result = runner.solve(genome,inputs)
    if len(result)!=len(inputs):
        raise RunError("invalid answer count")
    return tuple(integer(v) for v in result)

def evaluate(runner,genome,task):
    cases = task.goal.train + task.goal.holdout
    inputs = tuple(c.inputs for c in cases)
    first = checked_solve(runner,genome,inputs)
    second = tuple(reversed(checked_solve(runner,genome,tuple(reversed(inputs)))))
    if first != second:
        raise RunError("unstable or order-dependent policy")
    errors = tuple(abs(y-c.expected) for y,c in zip(first,cases))
    n = len(task.goal.train)
    return Evaluation(genome,first[:n],first[n:],errors[:n],errors[n:])

def external_score(runner,genome,task):
    inputs = tuple(c.inputs for c in task.external)
    first = checked_solve(runner,genome,inputs)
    second = tuple(reversed(checked_solve(runner,genome,tuple(reversed(inputs)))))
    if first!=second:
        raise RunError("unstable external behavior")
    errors = tuple(abs(y-c.expected) for y,c in zip(first,task.external))
    return {"correct":sum(e==0 for e in errors),"total":len(errors),"absolute_error":sum(errors)}

def novelty(vector, archive, k=3):
    """Mean normalized Hamming distance to k nearest distinct behaviors."""
    if not vector or k<1:
        raise ValueError("invalid novelty arguments")
    archive=tuple(archive)
    if any(len(other)!=len(vector) for other in archive):
        raise ValueError("incompatible behavioral signature")
    distances = sorted(sum(a!=b for a,b in zip(vector,other))
                       for other in set(archive))
    nearest = distances[:k]
    return Fraction(sum(nearest),len(vector)*len(nearest)) if nearest else Fraction(1)

def select_population(evaluations, size):
    """Keep the quality champion, then alternate novelty and quality."""
    if type(size) is not int or not 1<=size<=8:
        raise ValueError("invalid population size")
    by_digest = {e.genome.digest:e for e in evaluations}
    remaining = sorted(by_digest.values(),key=lambda e:(e.key,e.genome.digest),reverse=True)
    if not remaining:
        return ()
    selected = [remaining.pop(0)]
    while remaining and len(selected)<size:
        signatures = [e.train for e in selected]
        if len(selected)%2:
            index = max(range(len(remaining)),key=lambda i:
                        (novelty(remaining[i].train,signatures),remaining[i].key,remaining[i].genome.digest))
        else:
            index = 0
        selected.append(remaining.pop(index))
    return tuple(selected)

@dataclass(frozen=True, slots=True)
class ArchiveEntry:
    task: str
    family: str
    level: int
    genome: Genome
    correct: int
    total: int
    generation: int

    def __post_init__(self):
        if not isinstance(self.task,str) or not self.task or not isinstance(self.family,str):
            raise ValueError("invalid archive identity")
        if type(self.level) is not int or not 1<=self.level<=8 or type(self.genome) is not Genome:
            raise ValueError("invalid archive entry")
        if type(self.correct) is not int or type(self.total) is not int or not 0<=self.correct<=self.total<=256 or self.total==0:
            raise ValueError("invalid archive accuracy")
        if type(self.generation) is not int or self.generation<0:
            raise ValueError("invalid archive generation")

    def data(self):
        return {"task":self.task,"family":self.family,"level":self.level,
                "genome":self.genome.data(),"correct":self.correct,"total":self.total,
                "generation":self.generation}

    @classmethod
    def from_data(cls,data):
        return cls(data["task"],data["family"],data["level"],Genome.from_data(data["genome"]),
                   data["correct"],data["total"],data["generation"])

def retain_archive(entries, capacity=24):
    """Keep the strongest representative in each family/difficulty niche."""
    if not 1<=capacity<=48:
        raise ValueError("invalid archive capacity")
    cells = {}
    def quality(e):
        return (Fraction(e.correct,e.total),-e.genome.byte_size,e.generation,e.genome.digest)
    for entry in entries:
        niche = (entry.family,entry.level)
        if niche not in cells or quality(entry)>quality(cells[niche]):
            cells[niche]=entry
    return tuple(sorted(cells.values(),key=lambda e:(quality(e),e.family,e.level),reverse=True)[:capacity])

def transfer_candidates(learner, archive, family, limit=4):
    """Reuse complete genomes, then try independent module-level recombination.

    No assumption of compatibility: each transferred genome must pass evaluation.
    """
    ranked = sorted(archive,key=lambda e:(e.family==family,Fraction(e.correct,e.total),
                                            e.generation,e.genome.digest),reverse=True)
    # Reserve one donor opportunity for cross-family transfer when available.
    cross=next((e for e in ranked if e.family!=family),None)
    if cross is not None and ranked and ranked[0].family==family:
        ranked=[ranked[0],cross,*[e for e in ranked[1:] if e!=cross]]
    result,seen = [],{learner.digest}
    for entry in ranked:
        if len(result)>=limit:
            break
        if entry.genome.digest not in seen:
            seen.add(entry.genome.digest)
            result.append(entry.genome)
        if len(result)>=limit:
            break
        # Combine donor computational modules with the learner's own entrypoint
        # and rewriter; arbitrary custom module layouts are validated by execution.
        base,donor = learner.data(),entry.genome.data()
        transferable=[name for name in donor if name not in ("agent.py","evolver.py")]
        for name in transferable:
            base[name]=donor[name]
        if transferable:
            try:
                candidate=Genome.from_data(base)
            except ValueError:
                continue
            if candidate.digest not in seen:
                seen.add(candidate.digest)
                result.append(candidate)
    return tuple(result[:limit])
