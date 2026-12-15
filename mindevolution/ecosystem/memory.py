"""Cumulative knowledge and independently evaluated source recombination."""
from dataclasses import dataclass

from ..pyrewrite.genome import Genome
from .laws import Challenge

@dataclass(frozen=True,slots=True)
class Discovery:
    world: Challenge
    solver: Genome
    generation: int

    def data(self):
        return {"world":self.world.data(),"solver":self.solver.data(),"generation":self.generation}

    @classmethod
    def from_data(cls,data):
        if type(data["generation"]) is not int or data["generation"]<0:
            raise ValueError("invalid discovery generation")
        return cls(Challenge.from_data(data["world"]),Genome.from_data(data["solver"]),data["generation"])

def remember(archive,entry,capacity):
    index={d.world.id:d for d in archive}
    old=index.get(entry.world.id)
    if old is None or entry.solver.byte_size<old.solver.byte_size:
        index[entry.world.id]=entry
    return tuple(sorted(index.values(),key=lambda d:(d.generation,d.world.id),reverse=True)[:capacity])

def donors(learner,archive,limit):
    """Complete source transfer and callable donor-policy modules.

    A donor's imports may be incompatible. The result is only a candidate,
    never a trusted or automatically promoted discovery.
    """
    seen={learner.digest}
    result=[]
    for entry in archive:
        genome=entry.solver
        if genome.digest not in seen:
            seen.add(genome.digest)
            result.append(genome)
        if len(result)>=limit: break
        source=genome.data().get("policy.py")
        if source:
            files=learner.data()
            name="memory_"+genome.digest[:16]+".py"
            if name in files: continue
            support={k:v for k,v in genome.files if k not in ("agent.py","learner.py","policy.py")}
            if any(k in files and files[k]!=v for k,v in support.items()):
                continue
            files.update(support)
            files[name]=source
            try:
                merged=Genome.from_data(files)
            except ValueError:
                continue
            if merged.digest not in seen:
                seen.add(merged.digest)
                result.append(merged)
        if len(result)>=limit: break
    return tuple(result[:limit])
