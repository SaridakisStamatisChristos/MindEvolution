"""Trusted revision supervisor. Mutable application source never executes here."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import json
import sqlite3

from ..ecosystem.laws import canonical, digest, validate_value
from ..pyrewrite.genome import Genome
from ..pyrewrite.runner import RunError
from .contracts import Suite, qualify, stable_episode

SCHEMA = """
CREATE TABLE IF NOT EXISTS wa_config(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    suite TEXT NOT NULL, suite_id TEXT NOT NULL, image TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wa_revision(
    id INTEGER PRIMARY KEY, parent INTEGER REFERENCES wa_revision(id),
    genome TEXT NOT NULL, state TEXT NOT NULL, identity TEXT NOT NULL,
    kind TEXT NOT NULL, evidence TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wa_active(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    revision INTEGER NOT NULL REFERENCES wa_revision(id));
CREATE TABLE IF NOT EXISTS wa_pending(
    id INTEGER PRIMARY KEY, parent INTEGER NOT NULL REFERENCES wa_revision(id),
    genome TEXT NOT NULL, source_id TEXT NOT NULL, report TEXT NOT NULL,
    UNIQUE(parent,source_id));
"""

@dataclass(frozen=True,slots=True)
class Revision:
    id: int
    genome: Genome
    state_json: str
    @property
    def state(self):
        return json.loads(self.state_json)
    @property
    def identity(self):
        return digest({"genome":self.genome.data(),"state":self.state})

class Store:
    def __init__(self,path):
        self.db=sqlite3.connect(path,isolation_level=None,timeout=10)
        self.db.row_factory=sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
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

    def config(self):
        row=self.db.execute("SELECT * FROM wa_config WHERE singleton=1").fetchone()
        if row is None:
            raise ValueError("application not initialized")
        suite=Suite.from_data(json.loads(row["suite"]))
        if suite.identity!=row["suite_id"]:
            raise ValueError("suite integrity mismatch")
        return suite,row["image"]

    def current(self):
        row=self.db.execute("SELECT r.* FROM wa_active a JOIN wa_revision r ON r.id=a.revision").fetchone()
        if row is None:
            return None
        g=Genome.from_data(json.loads(row["genome"]))
        state=canonical(validate_value(json.loads(row["state"])))
        result=Revision(row["id"],g,state)
        if result.identity!=row["identity"]:
            raise ValueError("revision integrity mismatch")
        return result

    def _assert_parent(self,parent):
        current=self.current()
        if (None if current is None else current.id)!=parent:
            raise RuntimeError("stale application checkpoint")

    def _insert(self,parent,genome,state,kind,evidence):
        revision=Revision(0,genome,canonical(validate_value(state)))
        rid=self.db.execute("INSERT INTO wa_revision(parent,genome,state,identity,kind,evidence) VALUES(?,?,?,?,?,?)",
                            (parent,genome.canonical,revision.state_json,revision.identity,kind,canonical(evidence))).lastrowid
        self.db.execute("INSERT INTO wa_active VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET revision=excluded.revision",(rid,))
        return rid

    def initialize(self,suite,image,genome,state,evidence):
        with self.transaction():
            self._assert_parent(None)
            self.db.execute("INSERT INTO wa_config VALUES(1,?,?,?)",(canonical(suite.data()),suite.identity,image))
            return self._insert(None,genome,state,"initialize",evidence)

    def advance(self,parent,genome,state,evidence):
        with self.transaction():
            self._assert_parent(parent)
            if genome!=self.current().genome:
                raise ValueError("ordinary events cannot activate new source")
            return self._insert(parent,genome,state,"event",evidence)

    def stage(self,parent,genome,report):
        with self.transaction():
            self._assert_parent(parent)
            self.db.execute("INSERT INTO wa_pending(parent,genome,source_id,report) VALUES(?,?,?,?) "
                            "ON CONFLICT(parent,source_id) DO UPDATE SET report=excluded.report",
                            (parent,genome.canonical,genome.digest,canonical(report)))
            return self.db.execute("SELECT id FROM wa_pending WHERE parent=? AND source_id=?",(parent,genome.digest)).fetchone()[0]

    def pending(self,proposal):
        row=self.db.execute("SELECT * FROM wa_pending WHERE id=?",(proposal,)).fetchone()
        if row is None:
            raise KeyError("proposal not found")
        genome=Genome.from_data(json.loads(row["genome"]))
        if genome.digest!=row["source_id"]:
            raise ValueError("proposal integrity mismatch")
        return row["parent"],genome,json.loads(row["report"])

    def activate(self,parent,proposal,source_id,state,evidence):
        with self.transaction():
            self._assert_parent(parent)
            actual,genome,_=self.pending(proposal)
            if actual!=parent or genome.digest!=source_id:
                raise ValueError("proposal identity mismatch")
            return self._insert(parent,genome,state,"approved_source",evidence)

    def rollback(self):
        with self.transaction():
            active=self.current()
            if active is None:
                raise ValueError("not initialized")
            parent=self.db.execute("SELECT parent FROM wa_revision WHERE id=?",(active.id,)).fetchone()[0]
            if parent is None:
                raise ValueError("already at initial revision")
            self.db.execute("UPDATE wa_active SET revision=? WHERE singleton=1",(parent,))
            self.current()
            return parent

    def history(self):
        return [{"id":row["id"],"parent":row["parent"],"identity":row["identity"],
                 "kind":row["kind"],"evidence":json.loads(row["evidence"])}
                for row in self.db.execute("SELECT id,parent,identity,kind,evidence FROM wa_revision ORDER BY id")]

class Application:
    def __init__(self,store,runner):
        self.store,self.runner=store,runner
        self.image=runner.image_identity()

    def initialize(self,suite,genome):
        if self.store.current() is not None:
            raise ValueError("application already initialized")
        score=qualify(self.runner,genome,suite)
        state=stable_episode(self.runner,genome,{"mode":"reset","events":[]})["state"]
        rid=self.store.initialize(suite,self.image,genome,state,score.data())
        return {"revision":rid,"source":genome.digest,"score":score.data()}

    def _current(self):
        suite,image=self.store.config()
        if image!=self.image:
            raise RunError("runtime image changed")
        revision=self.store.current()
        if revision is None:
            raise ValueError("application not initialized")
        return revision,suite

    def status(self):
        rev,suite=self._current()
        return {"revision":rev.id,"source":rev.genome.digest,"state":rev.state,
                "modules":[name for name,_ in rev.genome.files],"suite":suite.identity,"runtime":self.image}

    def act(self,event):
        rev,_=self._current()
        response=stable_episode(self.runner,rev.genome,{"mode":"live","state":rev.state,
                                                      "events":[validate_value(event)]})
        rid=self.store.advance(rev.id,rev.genome,response["state"],{"event":event,"output":response["outputs"][0]})
        return {"revision":rid,"output":response["outputs"][0],"state":response["state"]}

    def _qualification(self,rev,suite,candidate):
        old=qualify(self.runner,rev.genome,suite)
        new=qualify(self.runner,candidate,suite)
        migrated=stable_episode(self.runner,candidate,{"mode":"migrate","state":rev.state,"events":[]})["state"]
        # The candidate must also accept the migrated state as its live state.
        stable_episode(self.runner,candidate,{"mode":"live","state":migrated,"events":[]})
        before,after=rev.genome.data(),candidate.data()
        return {"parent":rev.id,"source":candidate.digest,"suite":suite.identity,
                "old":old.data(),"new":new.data(),"no_regression":new.no_regression(old),
                "gain":sum(new.mask)-sum(old.mask),
                "changed":[name for name in sorted(set(before)&set(after)) if before[name]!=after[name]],
                "added":sorted(set(after)-set(before)),"removed":sorted(set(before)-set(after)),
                "migrated_state":migrated}

    def propose(self):
        rev,suite=self._current()
        candidate=self.runner.app_propose(rev.genome,{"files":rev.genome.data(),"state":rev.state,
                     "train":[e.data() for e in suite.train]})
        if type(candidate) is not Genome:
            raise RunError("invalid application proposal")
        if candidate.digest==rev.genome.digest:
            return {"status":"unchanged","source":candidate.digest}
        report=self._qualification(rev,suite,candidate)
        if not report["no_regression"]:
            return {"status":"rejected",**report}
        pid=self.store.stage(rev.id,candidate,report)
        return {"status":"awaiting_operator_approval","proposal":pid,**report}

    def inspect(self,proposal):
        parent,genome,report=self.store.pending(proposal)
        return {"proposal":proposal,"parent":parent,"source":genome.digest,
                "files":genome.data(),"qualification":report}

    def approve(self,proposal,source_id):
        rev,suite=self._current()
        parent,candidate,staged=self.store.pending(proposal)
        if parent!=rev.id or candidate.digest!=source_id:
            raise ValueError("approval must match the current parent and exact source digest")
        # Never trust a previously cached pass; re-execute external evaluation.
        report=self._qualification(rev,suite,candidate)
        if not report["no_regression"]:
            raise RunError("candidate failed requalification")
        if canonical(report)!=canonical(staged):
            raise RunError("qualification changed; prepare a new proposal")
        rid=self.store.activate(rev.id,proposal,source_id,report["migrated_state"],report)
        return {"status":"activated","revision":rid,**report}
