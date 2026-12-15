"""Transactional capability registry and append-only promotion history."""
from __future__ import annotations
from contextlib import contextmanager
import json
import sqlite3
from pathlib import Path
from .goals import Goal, evaluate, qualifies
from .program import Expr, parse

SCHEMA = """
CREATE TABLE IF NOT EXISTS goals(name TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, spec TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS worlds(goal TEXT PRIMARY KEY REFERENCES goals(name), spec TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS revisions(id INTEGER PRIMARY KEY, goal TEXT NOT NULL REFERENCES goals(name),
 parent INTEGER REFERENCES revisions(id), program TEXT NOT NULL, digest TEXT NOT NULL, evidence TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS active(goal TEXT PRIMARY KEY REFERENCES goals(name), revision INTEGER NOT NULL REFERENCES revisions(id));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, goal TEXT NOT NULL REFERENCES goals(name), kind TEXT NOT NULL,
 revision INTEGER NOT NULL REFERENCES revisions(id), detail TEXT NOT NULL);
"""

class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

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

    def goal(self, name: str) -> Goal:
        row = self.db.execute("SELECT spec,fingerprint FROM goals WHERE name=?", (name,)).fetchone()
        if row is None:
            raise KeyError(name)
        goal = Goal.from_data(json.loads(row["spec"]))
        if goal.name != name or goal.fingerprint != row["fingerprint"]:
            raise ValueError("goal integrity mismatch")
        return goal

    def register(self, goal: Goal, *, world=None):
        world_spec = None
        if world is not None:
            from .world import World
            if type(world) is not World or world.curriculum(goal.name) != goal:
                raise ValueError("world curriculum mismatch")
            world_spec = json.dumps(world.data(),sort_keys=True,separators=(",",":"))
        with self.transaction():
            existing = self.db.execute("SELECT fingerprint FROM goals WHERE name=?", (goal.name,)).fetchone()
            if existing:
                if existing["fingerprint"] != goal.fingerprint:
                    raise ValueError("goal already exists with different evidence; use a new name")
                registered = self.db.execute("SELECT spec FROM worlds WHERE goal=?",(goal.name,)).fetchone()
                if world_spec is not None and (registered is None or registered[0] != world_spec):
                    raise ValueError("world differs from registered environment")
                return
            self.db.execute("INSERT INTO goals VALUES(?,?,?)",(goal.name,goal.fingerprint,json.dumps(goal.data())))
            if world_spec is not None:
                self.db.execute("INSERT INTO worlds VALUES(?,?)",(goal.name,world_spec))
            baseline = Expr("c",value=0)
            rid = self._revision(goal, None, baseline)
            self.db.execute("INSERT INTO active VALUES(?,?)",(goal.name,rid))
            self._event(goal.name,"register",rid,{})

    def _revision(self, goal, parent, expr):
        evidence = {"goal":goal.fingerprint,"train":evaluate(expr,goal.train).data(),
                    "holdout":evaluate(expr,goal.holdout).data()}
        return self.db.execute("INSERT INTO revisions(goal,parent,program,digest,evidence) VALUES(?,?,?,?,?)",
            (goal.name,parent,expr.canonical,expr.digest,json.dumps(evidence))).lastrowid

    def _event(self, goal, kind, rid, detail):
        self.db.execute("INSERT INTO events(goal,kind,revision,detail) VALUES(?,?,?,?)",
                        (goal,kind,rid,json.dumps(detail)))

    def current(self, name: str) -> tuple[int, Expr]:
        goal = self.goal(name)
        row = self.db.execute("SELECT r.* FROM active a JOIN revisions r ON r.id=a.revision AND r.goal=a.goal WHERE a.goal=?",(name,)).fetchone()
        if row is None:
            raise ValueError("missing active revision")
        expr = parse(row["program"],goal.width)
        if expr.digest != row["digest"]:
            raise ValueError("program integrity mismatch")
        return row["id"], expr

    def promote(self, name: str, parent: int, candidate: Expr, detail: dict) -> bool:
        with self.transaction():
            goal = self.goal(name)
            actual, old = self.current(name)
            if actual != parent:
                raise RuntimeError("stale parent; retry against current revision")
            candidate.validate(goal.width)
            registered = self.db.execute("SELECT spec FROM worlds WHERE goal=?",(name,)).fetchone()
            if registered is not None:
                from .world import World
                world = World.from_data(json.loads(registered[0]))
                if world.curriculum(name) != goal:
                    raise ValueError("world integrity mismatch")
                if not world.nonregression(old,candidate):
                    self._event(name,"reject",parent,{**detail,"candidate":candidate.digest,"reason":"world regression"})
                    return False
            if not qualifies(old,candidate,goal):
                self._event(name,"reject",parent,{"candidate":candidate.digest,**detail})
                return False
            rid = self._revision(goal,parent,candidate)
            self.db.execute("UPDATE active SET revision=? WHERE goal=?",(rid,name))
            self._event(name,"promote",rid,detail)
            return True

    def rollback(self, name: str) -> int:
        with self.transaction():
            rid,_ = self.current(name)
            parent = self.db.execute("SELECT parent FROM revisions WHERE id=? AND goal=?",(rid,name)).fetchone()["parent"]
            if parent is None:
                raise ValueError("already at baseline")
            self.db.execute("UPDATE active SET revision=? WHERE goal=?",(parent,name))
            self.current(name)  # integrity check before commit
            self._event(name,"rollback",parent,{"from":rid})
            return parent

    def names(self):
        return tuple(r[0] for r in self.db.execute("SELECT name FROM goals ORDER BY name"))

    def history(self, name: str):
        self.goal(name)
        return [dict(row) for row in self.db.execute("SELECT * FROM events WHERE goal=? ORDER BY id",(name,))]
