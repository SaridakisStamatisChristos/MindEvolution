"""Co-evolutionary campaign with independent evidence and adaptive resources."""
from __future__ import annotations

from dataclasses import dataclass
from contextlib import contextmanager
import json
import sqlite3

from ..pyrewrite.genome import Genome
from ..pyrewrite.runner import RunError
from .bootstrap import initial_worlds,solver,teacher
from .laws import Challenge,LawError,canonical,digest
from .evaluation import Meter,seed_for,evaluate,audit,select,paired_meta
from .memory import Discovery,remember,donors
from .teachers import Teacher,invent,choose_teachers

@dataclass(frozen=True,slots=True)
class Config:
    calls: int = 120
    samples: int = 8
    search: int = 4000
    memory: int = 48
    initial_population: int = 2
    proposals: int = 2

    def __post_init__(self):
        if any(type(x) is not int for x in (self.calls,self.samples,self.search,self.memory,
                                               self.initial_population,self.proposals)):
            raise ValueError("configuration must use integers")
        if not (64<=self.calls and 2<=self.samples<=32 and 32<=self.search<=10000 and
                8<=self.memory and 1<=self.proposals<=4 and 1<=self.initial_population<=self.capacity):
            raise ValueError("invalid resource configuration")
    @property
    def capacity(self):
        # Resource-derived limit, not a fixed population ceiling.
        return max(2,(self.calls-40)//(2*self.proposals+6))
    def data(self):
        return {k:getattr(self,k) for k in ("calls","samples","search","memory",
                                           "initial_population","proposals")}

@dataclass(frozen=True,slots=True)
class State:
    seed: int
    generation: int
    config: Config
    image: str
    learner: Genome
    solvers: tuple[Genome,...]
    teachers: tuple[Teacher,...]
    worlds: tuple[Challenge,...]
    archive: tuple[Discovery,...]
    visits: tuple[tuple[str,int],...]
    target: int
    teacher_target: int

    def __post_init__(self):
        if type(self.seed) is not int or type(self.generation) is not int or self.generation<0:
            raise ValueError("invalid state counter")
        if not self.image or not 1<=self.target<=self.config.capacity or not 1<=self.teacher_target<=self.config.capacity:
            raise ValueError("invalid population target")
        if not 1<=len(self.solvers)<=self.config.capacity or not 1<=len(self.teachers)<=self.config.capacity:
            raise ValueError("invalid populations")
        if not 1<=len(self.worlds)<=self.config.memory or len(self.archive)>self.config.memory:
            raise ValueError("invalid knowledge capacity")
        for ids in ([g.digest for g in self.solvers],[t.genome.digest for t in self.teachers],
                    [w.id for w in self.worlds],[d.world.id for d in self.archive],
                    [k for k,_ in self.visits]):
            if len(set(ids))!=len(ids):
                raise ValueError("duplicate state identity")
        if any(type(v) is not int or v<1 for _,v in self.visits):
            raise ValueError("invalid visitation counts")

    def data(self):
        return {"seed":self.seed,"generation":self.generation,"config":self.config.data(),
                "image":self.image,"learner":self.learner.data(),
                "solvers":[g.data() for g in self.solvers],
                "teachers":[t.data() for t in self.teachers],"worlds":[w.data() for w in self.worlds],
                "archive":[a.data() for a in self.archive],"visits":[list(v) for v in self.visits],
                "target":self.target,"teacher_target":self.teacher_target}

    @classmethod
    def from_data(cls,d):
        return cls(d["seed"],d["generation"],Config(**d["config"]),d["image"],
                   Genome.from_data(d["learner"]),tuple(Genome.from_data(g) for g in d["solvers"]),
                   tuple(Teacher.from_data(t) for t in d["teachers"]),
                   tuple(Challenge.from_data(w) for w in d["worlds"]),
                   tuple(Discovery.from_data(a) for a in d["archive"]),
                   tuple((k,v) for k,v in d["visits"]),d["target"],d["teacher_target"])

class Store:
    def __init__(self,path):
        self.db=sqlite3.connect(path,isolation_level=None,timeout=10)
        self.db.row_factory=sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS eco_revisions(
          id INTEGER PRIMARY KEY,parent INTEGER REFERENCES eco_revisions(id),
          state TEXT NOT NULL,digest TEXT NOT NULL,report TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS eco_active(
          singleton INTEGER PRIMARY KEY CHECK(singleton=1),id INTEGER NOT NULL REFERENCES eco_revisions(id));
        """)
    def __enter__(self): return self
    def __exit__(self,*_): self.db.close()

    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def current(self):
        row=self.db.execute("SELECT r.* FROM eco_active a JOIN eco_revisions r ON r.id=a.id").fetchone()
        if row is None: return None
        raw=json.loads(row["state"])
        if digest(raw)!=row["digest"]:
            raise ValueError("checkpoint integrity failure")
        return row["id"],State.from_data(raw)

    def commit(self,parent,state,report):
        with self.tx():
            old=self.current()
            if (None if old is None else old[0])!=parent:
                raise RuntimeError("stale ecosystem checkpoint")
            if old is None:
                if state.generation!=0: raise ValueError("invalid initialization")
            elif (state.generation!=old[1].generation+1 or state.seed!=old[1].seed or
                  state.config!=old[1].config or state.image!=old[1].image):
                raise ValueError("invalid ecosystem transition")
            data=state.data()
            rid=self.db.execute("INSERT INTO eco_revisions(parent,state,digest,report) VALUES(?,?,?,?)",
                                (parent,canonical(data),digest(data),canonical(report))).lastrowid
            self.db.execute("INSERT INTO eco_active VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET id=excluded.id",(rid,))
            return rid

    def rollback(self):
        with self.tx():
            current=self.current()
            if current is None: raise ValueError("not initialized")
            parent=self.db.execute("SELECT parent FROM eco_revisions WHERE id=?",(current[0],)).fetchone()[0]
            if parent is None: raise ValueError("already at initial generation")
            self.db.execute("UPDATE eco_active SET id=? WHERE singleton=1",(parent,))
            self.current()
            return parent

    def history(self):
        return [{"id":r["id"],"parent":r["parent"],"digest":r["digest"],
                 "report":json.loads(r["report"])} for r in
                self.db.execute("SELECT id,parent,digest,report FROM eco_revisions ORDER BY id")]

def splits(world,seed,n,*,exclude=()):
    rows=world.cases(seed,n*3,exclude=exclude)
    return rows[:n],rows[n:2*n],rows[2*n:]

def structure(world):
    def visit(x):
        if type(x) is list:
            if x and type(x[0]) is str: yield x[0]
            for v in x: yield from visit(v)
        elif type(x) is dict:
            for k,v in x.items():
                yield "field:"+k
                yield from visit(v)
    return set(visit(world.data()))

def structural_novelty(world,known):
    a=structure(world)
    if not known: return 1000
    return min(1000*len(a.symmetric_difference(b))//max(1,len(a|b)) for b in map(structure,known))

class Ecosystem:
    def __init__(self,store,runner):
        self.store,self.runner=store,runner
        self.image=runner.image_identity()

    def initialize(self,*,seed=17,config=None,solvers=None,teachers=None,worlds=None):
        config=Config() if config is None else config
        solvers=(solver(),solver("wide")) if solvers is None else tuple(solvers)
        teachers=(Teacher(teacher()),Teacher(teacher("structure"))) if teachers is None else tuple(Teacher(t) for t in teachers)
        worlds=initial_worlds() if worlds is None else tuple(worlds)
        state=State(seed,0,config,self.image,solvers[0],solvers[:config.initial_population],
                    teachers[:config.initial_population],worlds[:config.memory],(),(),
                    config.initial_population,config.initial_population)
        self.store.commit(None,state,{"kind":"initialize"})
        return self.status()

    def current(self):
        current=self.store.current()
        if current is None: raise ValueError("initialize ecosystem first")
        if current[1].image!=self.image: raise RunError("runtime identity changed")
        return current

    def status(self):
        rid,s=self.current()
        return {"checkpoint":rid,"generation":s.generation,"digest":digest(s.data()),
                "learner":s.learner.digest,"solver_population":len(s.solvers),
                "teacher_population":len(s.teachers),"solver_target":s.target,
                "teacher_target":s.teacher_target,"resource_capacity":s.config.capacity,
                "worlds":len(s.worlds),"discoveries":len(s.archive),"config":s.config.data()}

    def step(self):
        rid,s=self.current()
        cfg=s.config
        meter=Meter(self.runner,cfg.calls)
        seed=lambda ns,i=0:seed_for(s.seed,ns,s.generation,i)
        visits=dict(s.visits)
        failures=[]
        teacher_children=[]
        teacher_lineage=[]
        origins={}
        candidates=[]
        # Reserve calls for actual solver adaptation and separate audit/meta trials.
        meter.ceiling=max(8,cfg.calls//4)
        context_worlds=s.worlds[:min(8,len(s.worlds))]
        for i,t in enumerate(s.teachers):
            if meter.remaining<2: break
            try:
                worlds,children,rejected=invent(meter,t,context_worlds,seed=seed("teacher",i),limit=cfg.proposals)
                teacher_children.extend(children)
                teacher_lineage.extend({"parent":t.genome.digest,"child":child.genome.digest} for child in children)
                for w in worlds:
                    if w.id not in origins:
                        origins[w.id]=t.genome.digest
                        candidates.append(w)
                if rejected: failures.append({"phase":"teacher","rejected":rejected})
            except (RunError,LawError,TypeError) as exc:
                failures.append({"phase":"teacher","reason":str(exc)[:160]})
        # Seed worlds remain available, but new teacher-generated worlds compete.
        for w in sorted(s.worlds,key=lambda w:(visits.get(w.id,0),seed_for(s.seed,w.id,s.generation))):
            if w.id not in origins:
                origins[w.id]=None
                candidates.append(w)
        valid=[]
        known=[d.world for d in s.archive]
        for i,w in enumerate(candidates):
            if meter.remaining<1: break
            try:
                tr,ho,ext=splits(w,seed("world",i),cfg.samples)
                pre=meter.predict(s.learner,ho,repeat=False)
                correct=sum(a==canonical(y) for a,(_,y) in zip(pre,ho))
                novelty=structural_novelty(w,known)
                # Competence frontier: prefer nontrivial, partially mastered worlds,
                # with novelty and visitation pressure; no difficulty levels.
                rank=(cfg.samples-abs(2*correct-cfg.samples)-visits.get(w.id,0),
                      -visits.get(w.id,0),int(origins[w.id] is not None),
                      novelty,seed("rank",i))
                valid.append((rank,w,(tr,ho,ext),correct))
            except (RunError,LawError,TypeError) as exc:
                failures.append({"phase":"world","world":w.id,"reason":str(exc)[:160]})
        if not valid:
            raise RunError("no valid world; prior checkpoint preserved")
        _,world,(train,holdout,external),pre=max(valid,key=lambda x:x[0])
        # Preserve a second, distinct rule for paired learner evaluation.
        alternates=[x for x in valid if x[1].id!=world.id]
        alternate=min(alternates,key=lambda x:seed_for(s.seed,"meta-world:"+x[1].id,s.generation)) if alternates else None
        meter.ceiling=cfg.calls-24
        transfers=donors(s.learner,s.archive,min(max(2,s.target),4))
        pool=list({g.digest:g for g in (s.learner,*s.solvers,*transfers)}.values())
        scores={}
        lineage=[]
        attempted=set()
        def offer(g):
            if g.digest in attempted or meter.remaining<2:
                return
            attempted.add(g.digest)
            try:
                scores[g.digest]=evaluate(meter,g,train,holdout)
            except (RunError,LawError) as exc:
                failures.append({"phase":"solver","genome":g.digest,"reason":str(exc)[:160]})
        for g in pool:
            offer(g)
        parents=select(scores.values(),s.target)
        if not parents: raise RunError("no executable solver; checkpoint preserved")
        parent_best=max(e.holdout_correct for e in scores.values())
        # Give recombined memory carriers a chance to generate children even
        # when their current task-local score is not yet competitive.
        carriers=[scores[g.digest] for g in transfers if g.digest in scores and
                  any(name.startswith("memory_") for name,_ in g.files)]
        proposers=list({p.genome.digest:p for p in (*parents,*carriers[:1])}.values())
        for i,parent in enumerate(proposers):
            if meter.remaining<3: break
            try:
                children=meter.propose(parent.genome,train,seed=seed("solver",i),
                                       budget=cfg.search,limit=cfg.proposals)
                for child in children:
                    lineage.append({"parent":parent.genome.digest,"child":child.digest})
                    offer(child)
            except (RunError,LawError) as exc:
                failures.append({"phase":"rewrite","reason":str(exc)[:160]})
        selected=select(scores.values(),s.target)
        champion=selected[0]
        meter.ceiling=cfg.calls
        try:
            external_correct=audit(meter,champion.genome,external)
            external_valid=True
        except (RunError,LawError) as exc:
            external_correct=0
            external_valid=False
            failures.append({"phase":"audit","reason":str(exc)[:160]})
        # The global learner is only replaced on paired fresh-world evidence.
        learner=s.learner
        meta=None
        challenger=next((e.genome for e in selected if e.genome.digest!=learner.digest and
                         any(p["child"]==e.genome.digest for p in lineage)),None)
        if alternate is not None and challenger is not None and meter.remaining>=18:
            _,other,prior,_=alternate
            try:
                fresh=splits(other,seed("meta"),cfg.samples,
                             exclude=tuple(x for group in prior for x,_ in group))
                meta=paired_meta(meter,learner,challenger,fresh,seed=seed("meta-rewrite"),
                                 budget=cfg.search,limit=1)
                meta["world"]=other.id
                if meta["accepted"]: learner=challenger
            except (RunError,LawError) as exc:
                failures.append({"phase":"meta","reason":str(exc)[:160]})
        archive=s.archive
        if external_valid and external_correct==cfg.samples and champion.holdout_correct==cfg.samples:
            archive=remember(archive,Discovery(world,champion.genome,s.generation),cfg.memory)
        visits[world.id]=visits.get(world.id,0)+1
        # Give teachers credit for measured learning progress, not mere failure.
        reward=(max(0,champion.holdout_correct-parent_best) if external_valid else 0)
        if external_valid and external_correct==cfg.samples and parent_best<cfg.samples:
            reward+=1
        target=s.target
        if external_correct<cfg.samples and meter.used<cfg.calls*9//10:
            target=min(cfg.capacity,target+1)
        elif external_correct==cfg.samples and len({e.signature for e in selected})<=1:
            target=max(1,target-1)
        teacher_target=s.teacher_target
        generated=sum(origins[w.id] is not None for _,w,_,_ in valid)
        new_valid=sum(origins[w.id] is not None and w.id not in {old.id for old in s.worlds}
                      for _,w,_,_ in valid)
        if new_valid and reward>0: teacher_target=min(cfg.capacity,teacher_target+1)
        elif not generated: teacher_target=max(2,teacher_target-1)
        if teacher_children: teacher_target=max(2,teacher_target)
        teachers=choose_teachers(s.teachers,teacher_children,teacher_target,origins[world.id],reward)
        # Keep new valid worlds, selected rule, and older worlds within memory capacity.
        world_pool=list({w.id:w for w in (world,*[w for _,w,_,_ in valid],*s.worlds)}.values())
        world_pool=tuple(world_pool[:cfg.memory])
        # Fill newly opened population slots with evaluated candidates, never untested code.
        survivors=select(scores.values(),target)
        state=State(s.seed,s.generation+1,cfg,s.image,learner,tuple(e.genome for e in survivors),
                    teachers,world_pool,archive,tuple(sorted(visits.items())),target,teacher_target)
        report={"kind":"generation","generation":s.generation,"world":world.data(),"world_id":world.id,
                "teacher":origins[world.id],"teacher_reward":reward,"generated_valid":generated,
                "teacher_offspring":len(teacher_children),"teacher_lineage":teacher_lineage,"novel_worlds":new_valid,
                "evidence_digests":{"train":digest(train),"holdout":digest(holdout),"external":digest(external)},"pre":pre,"parent_best":parent_best,"champion":champion.data(),
                "external":{"valid":external_valid,"correct":external_correct,"total":cfg.samples},
                "meta":meta,"transfers":[g.digest for g in transfers],"lineage":lineage,
                "solver_target":target,"teacher_target":teacher_target,"archive":len(archive),
                "solver_population":len(survivors),"teacher_population":len(teachers),
                "teacher_population_digests":[t.genome.digest for t in teachers],
                "evaluated":len(scores),"calls":meter.used,"call_limit":cfg.calls,"failures":failures}
        new=self.store.commit(rid,state,report)
        return {"checkpoint":new,**report}

    def run(self,rounds):
        if type(rounds) is not int or rounds<1:
            raise ValueError("positive generation count required")
        return [self.step() for _ in range(rounds)]
