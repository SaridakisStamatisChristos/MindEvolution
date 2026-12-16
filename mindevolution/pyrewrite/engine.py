"""Persistent source evolution with external evaluation and atomic promotion."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3

from ..goals import Goal, Score
from ..program import integer
from .genome import Genome
from .runner import RunError
from .seed import seed_genome

SCHEMA = """
CREATE TABLE IF NOT EXISTS py_goals(
 name TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, spec TEXT NOT NULL, image TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS py_revisions(
 id INTEGER PRIMARY KEY, goal TEXT NOT NULL REFERENCES py_goals(name),
 parent INTEGER REFERENCES py_revisions(id), genome TEXT NOT NULL,
 digest TEXT NOT NULL, evidence TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS py_active(
 goal TEXT PRIMARY KEY REFERENCES py_goals(name), revision INTEGER NOT NULL REFERENCES py_revisions(id));
CREATE TABLE IF NOT EXISTS py_events(
 id INTEGER PRIMARY KEY, goal TEXT NOT NULL REFERENCES py_goals(name),
 revision INTEGER NOT NULL REFERENCES py_revisions(id), kind TEXT NOT NULL, detail TEXT NOT NULL);
"""

@dataclass(frozen=True, slots=True)
class Snapshot:
    goal: Goal
    image: str
    revision: int
    genome: Genome
    evidence: dict

class Registry:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(path,isolation_level=None,timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.db.close()

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise

    def names(self):
        return tuple(row[0] for row in self.db.execute("SELECT name FROM py_goals ORDER BY name"))

    def snapshot(self,name: str) -> Snapshot:
        row = self.db.execute("""
            SELECT g.spec,g.fingerprint,g.image,r.id,r.genome,r.digest,r.evidence
            FROM py_goals g JOIN py_active a ON a.goal=g.name
            JOIN py_revisions r ON r.id=a.revision AND r.goal=g.name WHERE g.name=?
        """,(name,)).fetchone()
        if row is None:
            raise KeyError(name)
        goal = Goal.from_data(json.loads(row["spec"]))
        genome = Genome.from_data(json.loads(row["genome"]))
        if goal.name != name or goal.fingerprint != row["fingerprint"] or genome.digest != row["digest"]:
            raise ValueError("stored content integrity mismatch")
        return Snapshot(goal,row["image"],row["id"],genome,json.loads(row["evidence"]))

    def _revision(self,name,parent,genome,evidence):
        return self.db.execute(
            "INSERT INTO py_revisions(goal,parent,genome,digest,evidence) VALUES(?,?,?,?,?)",
            (name,parent,genome.canonical,genome.digest,json.dumps(evidence,sort_keys=True))).lastrowid

    def _event(self,name,rid,kind,detail):
        self.db.execute("INSERT INTO py_events(goal,revision,kind,detail) VALUES(?,?,?,?)",
                        (name,rid,kind,json.dumps(detail,sort_keys=True)))

    def _register(self,goal,image,genome,evidence):
        with self._transaction():
            if goal.name in self.names():
                existing = self.snapshot(goal.name)
                if existing.goal != goal or existing.image != image:
                    raise ValueError("goal or runtime identity changed; use a new name")
                return
            self.db.execute("INSERT INTO py_goals VALUES(?,?,?,?)",
                            (goal.name,goal.fingerprint,json.dumps(goal.data()),image))
            rid = self._revision(goal.name,None,genome,evidence)
            self.db.execute("INSERT INTO py_active VALUES(?,?)",(goal.name,rid))
            self._event(goal.name,rid,"register",{"digest":genome.digest})

    def _decide(self, snapshot, winner, evidence, detail):
        name = snapshot.goal.name
        with self._transaction():
            current = self.snapshot(name)
            if current.revision != snapshot.revision:
                raise RuntimeError("stale revision; rerun qualification")
            if winner is None:
                self._event(name,current.revision,"reject",detail)
                return current.revision
            rid = self._revision(name,current.revision,winner,evidence)
            self.db.execute("UPDATE py_active SET revision=? WHERE goal=?",(rid,name))
            self._event(name,rid,"promote",detail)
            return rid

    def rollback(self,name):
        with self._transaction():
            snap = self.snapshot(name)
            row = self.db.execute("SELECT parent FROM py_revisions WHERE id=? AND goal=?",
                                  (snap.revision,name)).fetchone()
            parent = row["parent"]
            if parent is None:
                raise ValueError("already at baseline")
            self.db.execute("UPDATE py_active SET revision=? WHERE goal=?",(parent,name))
            self.snapshot(name)
            self._event(name,parent,"rollback",{"from":snap.revision})
            return parent

    def history(self,name):
        self.snapshot(name)
        return [{"id":row["id"],"revision":row["revision"],"kind":row["kind"],
                 "detail":json.loads(row["detail"])}
                for row in self.db.execute("SELECT * FROM py_events WHERE goal=? ORDER BY id",(name,))]

@dataclass(frozen=True, slots=True)
class Qualification:
    train: Score
    holdout: Score

    @property
    def key(self):
        errors = self.train.errors + self.holdout.errors
        return (sum(x == 0 for x in errors),-sum(errors),-self.train.size)

    def data(self):
        # Score.size measures source bytes in this backend, not DSL nodes.
        def encode(score):
            return {"correct":score.correct,"total":len(score.errors),
                    "absolute_error":sum(score.errors),"source_bytes":score.size}
        return {"train":encode(self.train),"holdout":encode(self.holdout)}

    def improves(self, old):
        return (len(self.train.errors)==len(old.train.errors) and
                len(self.holdout.errors)==len(old.holdout.errors) and
                self.key > old.key and
                all(y <= x for x,y in zip(old.train.errors,self.train.errors)) and
                all(y <= x for x,y in zip(old.holdout.errors,self.holdout.errors)))

class PythonAgent:
    def __init__(self, registry: Registry, runner):
        self.registry = registry
        self.runner = runner
        self.image = runner.image_identity()

    def _evaluate(self,genome,goal):
        def split(cases):
            inputs = tuple(c.inputs for c in cases)
            a = self.runner.solve(genome,inputs)
            b = tuple(reversed(self.runner.solve(genome,tuple(reversed(inputs)))))
            if a != b:
                raise RunError("unstable or order-dependent outputs")
            if len(a) != len(cases):
                raise RunError("invalid answer count")
            return Score(tuple(abs(integer(v)-c.expected) for v,c in zip(a,cases)),genome.byte_size)
        return Qualification(split(goal.train),split(goal.holdout))

    def _snapshot(self,name):
        snap = self.registry.snapshot(name)
        if snap.image != self.image:
            raise RunError("runtime image changed; qualification is not transferable")
        return snap

    def register(self,goal: Goal,genome: Genome | None = None):
        if goal.name in self.registry.names():
            current = self._snapshot(goal.name)
            if current.goal != goal:
                raise ValueError("goal already exists with different evidence")
            if genome is not None and current.genome != genome:
                raise ValueError("existing goal cannot be replaced by registration")
            return self.status(goal.name)
        genome = seed_genome() if genome is None else genome
        evidence = self._evaluate(genome,goal).data()
        self.registry._register(goal,self.image,genome,evidence)
        return self.status(goal.name)

    def status(self,name):
        snap = self._snapshot(name)
        return {"goal":name,"revision":snap.revision,"digest":snap.genome.digest,
                "modules":[path for path,_ in snap.genome.files],"source_bytes":snap.genome.byte_size,
                "runtime_image":snap.image,"evidence":snap.evidence}

    def act(self,name,inputs):
        snap = self._snapshot(name)
        if len(inputs) != snap.goal.width:
            raise ValueError("input width mismatch")
        for value in inputs:
            integer(value)
        answers=self.runner.solve(snap.genome,(tuple(inputs),))
        if len(answers)!=1:
            raise RunError("invalid answer count")
        return integer(answers[0])

    def _select(self,snap,candidates,old):
        if len(candidates)>4:
            raise ValueError("at most four proposals per cycle")
        winner = None
        best = old
        records = []
        seen = {snap.genome.digest}
        for candidate in candidates:
            if type(candidate) is not Genome:
                raise ValueError("invalid candidate")
            if candidate.digest in seen:
                records.append({"digest":candidate.digest,"result":"duplicate"})
                continue
            seen.add(candidate.digest)
            try:
                score = self._evaluate(candidate,snap.goal)
            except (RunError,ValueError) as exc:
                records.append({"digest":candidate.digest,"result":"execution_failure",
                                "reason":str(exc)[:160]})
                continue
            qualifies = score.improves(old)
            records.append({"digest":candidate.digest,"result":"qualified" if qualifies else "regression_or_no_gain",
                            "score":score.data()})
            if qualifies and score.key > best.key:
                winner,best = candidate,score
        changed = [] if winner is None else sorted(
            name for name in set(snap.genome.data()) | set(winner.data())
            if snap.genome.data().get(name) != winner.data().get(name))
        detail = {"parent_digest":snap.genome.digest,"candidates":records,
                  "changed_modules":changed,"winner":None if winner is None else winner.digest}
        self.registry._decide(snap,winner,best.data(),detail)
        return {"accepted":winner is not None,**detail,"state":self.status(snap.goal.name)}

    def evolve(self,name,*,search_budget=5000,seed=17):
        if type(search_budget) is not int or not 32 <= search_budget <= 10000:
            raise ValueError("search budget must be 32..10000")
        if type(seed) is not int or abs(seed)>1000000000:
            raise ValueError("invalid seed")
        snap = self._snapshot(name)
        old = self._evaluate(snap.genome,snap.goal)
        context = {"files":snap.genome.data(),"goal":name,
                   "train":snap.goal.data()["train"],"revision":snap.revision,
                   "train_score":old.data()["train"],"search_budget":search_budget,"seed":seed}
        # Holdout inputs and labels never enter the rewrite request.
        try:
            proposals = self.runner.rewrite(snap.genome,context)
        except RunError as exc:
            detail = {"parent_digest":snap.genome.digest,"reason":str(exc)[:160]}
            self.registry._decide(snap,None,old.data(),detail)
            return {"accepted":False,**detail,"state":self.status(name)}
        return self._select(snap,proposals,old)

    def propose(self,name,candidate):
        snap = self._snapshot(name)
        return self._select(snap,(candidate,),self._evaluate(snap.genome,snap.goal))

    def cycle(self,*,rounds=1,search_budget=5000,seed=17):
        if type(rounds) is not int or not 1 <= rounds <= 20:
            raise ValueError("rounds must be 1..20")
        names = self.registry.names()
        if len(names)>32:
            raise ValueError("cycle supports at most 32 registered goals")
        results = []
        for i in range(rounds):
            order = sorted(names,key=lambda n: (
                self.status(n)["evidence"]["train"]["correct"] /
                self.status(n)["evidence"]["train"]["total"],n))
            for j,name in enumerate(order):
                results.append(self.evolve(name,search_budget=search_budget,seed=seed+i*len(order)+j))
        return results
