"""Persistent multi-agent evolutionary research campaign.

The trusted host controls tasks, evidence, selection and checkpoints.
Mutable Python only runs via the separate execution backend.
"""
from __future__ import annotations

from dataclasses import dataclass
from contextlib import contextmanager
import hashlib
import json
import sqlite3

from ..pyrewrite.genome import Genome
from ..pyrewrite.runner import RunError
from .bootstrap import bootstrap
from .curriculum import Curriculum,derive_seed,navigation_rollout
from .population import (ArchiveEntry,checked_solve,evaluate,external_score,
                         retain_archive,select_population,transfer_candidates)
from .meta import proposals,compare_learners,learning_trial

@dataclass(frozen=True,slots=True)
class Config:
    population: int = 3
    budget: int = 5000
    proposals_per_parent: int = 2
    meta_count: int = 2
    archive_capacity: int = 24

    def __post_init__(self):
        for v,lo,hi in ((self.population,2,8),(self.budget,32,10000),
                        (self.proposals_per_parent,1,4),(self.meta_count,1,6),
                        (self.archive_capacity,1,48)):
            if type(v) is not int or not lo<=v<=hi:
                raise ValueError("invalid campaign configuration")
    def data(self):
        return {k:getattr(self,k) for k in ("population","budget","proposals_per_parent",
                                           "meta_count","archive_capacity")}

@dataclass(frozen=True,slots=True)
class State:
    curriculum: Curriculum
    config: Config
    learner: Genome
    population: tuple[Genome,...]
    archive: tuple[ArchiveEntry,...]
    image: str

    def __post_init__(self):
        if not isinstance(self.image,str) or not self.image:
            raise ValueError("invalid runtime identity")
        if type(self.population) is not tuple or not 1<=len(self.population)<=self.config.population:
            raise ValueError("invalid checkpoint population")
        if any(type(g) is not Genome for g in (self.learner,*self.population)):
            raise ValueError("invalid checkpoint genome")
        if len({g.digest for g in self.population})!=len(self.population):
            raise ValueError("duplicate population members")
        if type(self.archive) is not tuple or len(self.archive)>self.config.archive_capacity:
            raise ValueError("invalid checkpoint archive")

    def data(self):
        return {"curriculum":self.curriculum.data(),"config":self.config.data(),
                "learner":self.learner.data(),"population":[g.data() for g in self.population],
                "archive":[a.data() for a in self.archive],"image":self.image}

    @classmethod
    def from_data(cls,data):
        return cls(Curriculum.from_data(data["curriculum"]),Config(**data["config"]),
                   Genome.from_data(data["learner"]),tuple(Genome.from_data(g) for g in data["population"]),
                   tuple(ArchiveEntry.from_data(a) for a in data["archive"]),data["image"])

    @property
    def canonical(self):
        return json.dumps(self.data(),sort_keys=True,separators=(",",":"),ensure_ascii=False)

    @property
    def digest(self):
        return hashlib.sha256(self.canonical.encode()).hexdigest()

class CampaignStore:
    """Append-only checkpoints with a transactional active pointer."""
    def __init__(self,path):
        self.db=sqlite3.connect(path,isolation_level=None,timeout=10)
        self.db.row_factory=sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS oe_checkpoints(
          id INTEGER PRIMARY KEY,parent INTEGER REFERENCES oe_checkpoints(id),
          state TEXT NOT NULL,digest TEXT NOT NULL,report TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS oe_active(
          singleton INTEGER PRIMARY KEY CHECK(singleton=1),id INTEGER NOT NULL REFERENCES oe_checkpoints(id));
        """)

    def __enter__(self): return self
    def __exit__(self,*_): self.db.close()

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def current(self):
        row=self.db.execute("SELECT c.* FROM oe_active a JOIN oe_checkpoints c ON c.id=a.id").fetchone()
        if row is None:
            return None
        state=State.from_data(json.loads(row["state"]))
        if state.digest!=row["digest"]:
            raise ValueError("checkpoint digest mismatch")
        return row["id"],state

    def _insert(self,parent,state,report):
        rid=self.db.execute("INSERT INTO oe_checkpoints(parent,state,digest,report) VALUES(?,?,?,?)",
                            (parent,state.canonical,state.digest,json.dumps(report,sort_keys=True))).lastrowid
        self.db.execute("INSERT INTO oe_active VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET id=excluded.id",(rid,))
        return rid

    def initialize(self,state):
        with self.transaction():
            if self.current() is not None:
                raise ValueError("campaign already initialized")
            return self._insert(None,state,{"kind":"initialize"})

    def commit(self,parent,state,report):
        with self.transaction():
            active=self.current()
            if active is None or active[0]!=parent:
                raise RuntimeError("stale campaign checkpoint")
            old=active[1]
            if state.curriculum.generation!=old.curriculum.generation+1 or state.image!=old.image or state.config!=old.config:
                raise ValueError("invalid checkpoint transition")
            return self._insert(parent,state,report)

    def rollback(self):
        with self.transaction():
            active=self.current()
            if active is None:
                raise ValueError("campaign not initialized")
            parent=self.db.execute("SELECT parent FROM oe_checkpoints WHERE id=?",(active[0],)).fetchone()[0]
            if parent is None:
                raise ValueError("already at initial checkpoint")
            self.db.execute("UPDATE oe_active SET id=? WHERE singleton=1",(parent,))
            self.current()
            return parent

    def history(self):
        return [{"id":row["id"],"parent":row["parent"],"digest":row["digest"],
                 "report":json.loads(row["report"])} for row in
                self.db.execute("SELECT id,parent,digest,report FROM oe_checkpoints ORDER BY id")]

class Campaign:
    def __init__(self,store,runner):
        self.store=store
        self.runner=runner
        self.image=runner.image_identity()

    def initialize(self,*,seed=17,config=None,genome=None):
        config=Config() if config is None else config
        learner=bootstrap() if genome is None else genome
        population=(learner,)
        if genome is None:
            population=tuple(bootstrap(s) for s in ("beam","predicates","conditional")[:config.population])
        state=State(Curriculum(seed),config,learner,population,(),self.image)
        self.store.initialize(state)
        return self.status()

    def _current(self):
        active=self.store.current()
        if active is None:
            raise ValueError("initialize campaign first")
        if active[1].image!=self.image:
            raise RunError("runtime identity changed")
        return active

    def status(self):
        rid,state=self._current()
        return {"checkpoint":rid,"digest":state.digest,"generation":state.curriculum.generation,
                "curriculum":state.curriculum.data(),"config":state.config.data(),
                "learner":state.learner.digest,"population":[g.digest for g in state.population],
                "archive":[{"family":a.family,"level":a.level,"task":a.task,
                            "accuracy":[a.correct,a.total],"digest":a.genome.digest}
                           for a in state.archive],"runtime_image":state.image}

    def step(self):
        rid,state=self._current()
        config,cur=state.config,state.curriculum
        task=cur.next_task()
        seed=derive_seed(cur.seed,"proposal",cur.generation) % 1000000000
        # The globally qualified learner always participates. Other agents are
        # task-local competitors, not replacements of the global learner.
        pool=[state.learner,*state.population]
        transfers=transfer_candidates(state.learner,state.archive,task.family)
        pool.extend(transfers)
        parents=list({g.digest:g for g in pool}.values())
        scores={}
        failures=[]
        def offer(g):
            if g.digest in scores:
                return
            try:
                scores[g.digest]=evaluate(self.runner,g,task)
            except (RunError,ValueError) as exc:
                failures.append({"digest":g.digest,"reason":str(exc)[:160]})
        for g in parents:
            offer(g)
        parent_scores=select_population(scores.values(),config.population)
        if not parent_scores:
            raise RunError("no executable population; checkpoint preserved")
        proposed=set()
        ancestry=[]
        for i,parent in enumerate(parent_scores):
            try:
                children=proposals(self.runner,parent.genome,task,budget=config.budget,
                                   seed=(seed+i)%1000000000,revision=cur.generation,
                                   limit=config.proposals_per_parent)
            except (RunError,ValueError) as exc:
                failures.append({"digest":parent.genome.digest,"reason":str(exc)[:160]})
                continue
            for child in children:
                proposed.add(child.digest)
                ancestry.append({"parent":parent.genome.digest,"child":child.digest})
                offer(child)
        selected=select_population(scores.values(),config.population)
        champion=selected[0]
        # Independent audit examples are measured AFTER task selection.
        audit_valid=True
        try:
            audit=external_score(self.runner,champion.genome,task)
        except (RunError,ValueError) as exc:
            audit_valid=False
            audit={"correct":0,"total":len(task.external),"absolute_error":None,"reason":str(exc)[:160]}
        world=None
        if task.family=="navigation":
            try:
                world=navigation_rollout(lambda xs:checked_solve(self.runner,champion.genome,xs),
                                         radius=min(8,cur.levels[-1]+2))
            except (RunError,ValueError) as exc:
                audit_valid=False
                radius=min(8,cur.levels[-1]+2)
                world={"successes":0,"starts":(radius*2+1)**2-1,"reason":str(exc)[:160]}
        entries=state.archive
        if audit_valid and audit["correct"]>0 and champion.data()["holdout"]["correct"]>0:
            entries=(*entries,ArchiveEntry(task.key,task.family,task.level,champion.genome,
                     champion.data()["holdout"]["correct"],len(task.goal.holdout),cur.generation))
        archive=retain_archive(entries,config.archive_capacity)
        # Compare a changed source strategy as a whole learning system,
        # not merely its score on the current task. Meta tasks use a separate seed namespace.
        def strategy_changed(genome):
            old,new=state.learner.data(),genome.data()
            return any(old.get(name)!=new.get(name) for name in set(old)|set(new)
                       if name!="policy.py")
        challenger=next((e.genome for e in selected if e.genome.digest in proposed and
                         e.genome.digest!=state.learner.digest and strategy_changed(e.genome)),None)
        meta=None
        learner=state.learner
        if challenger is not None:
            meta=compare_learners(self.runner,state.learner,challenger,cur.meta_tasks(config.meta_count),
                                  budget=config.budget,seed=seed,limit=config.proposals_per_parent)
            if meta["accepted"]:
                learner=challenger
        # This additional fresh task is not used to select the learner.
        fresh=learning_trial(self.runner,learner,cur.audit_task(),budget=config.budget,
                             seed=seed,limit=config.proposals_per_parent)
        mastery=audit["correct"] if audit_valid else 0
        if world is not None and world["successes"]!=world["starts"]:
            mastery=min(mastery,audit["total"]-1)
        next_state=State(cur.advance(mastery,audit["total"]),config,learner,
                         tuple(e.genome for e in selected),archive,self.image)
        report={"kind":"generation","generation":cur.generation,"task":task.key,
                "family":task.family,"level":task.level,"task_seed":task.seed,"goal_fingerprint":task.goal.fingerprint,
                "parents":[e.data() for e in parent_scores],
                "selected":[e.data() for e in selected],"champion":champion.data(),
                "external":audit,"external_valid":audit_valid,"world":world,"meta":meta,
                "fresh_learner_audit":{"task":cur.audit_task().key,**fresh},
                "transfer_candidates":[g.digest for g in transfers],"ancestry":ancestry,
                "unique_evaluations":len(scores),"failed":failures,
                "learner_before":state.learner.digest,"learner_after":learner.digest}
        new_id=self.store.commit(rid,next_state,report)
        return {"checkpoint":new_id,**report}

    def run(self,rounds=1):
        if type(rounds) is not int or not 1<=rounds<=20:
            raise ValueError("rounds must be 1..20")
        return [self.step() for _ in range(rounds)]
