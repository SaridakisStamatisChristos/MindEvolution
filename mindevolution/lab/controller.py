"""Batch hypothesis generation without automatic source activation.

All trial proposals originate from the exact operator-approved active revision.
Unreviewed source is executed only for isolated evaluation and cannot become
a proposal parent. The immutable supervisor owns the ledger and approval.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from ..ecosystem.laws import canonical, digest
from ..ecosystem.evaluation import seed_for
from ..pyrewrite.genome import Genome
from ..pyrewrite.runner import RunError
from ..wholeapp.contracts import qualify
from ..wholeapp.controller import Application, Store
from .bank import Bank

SCHEMA = """
CREATE TABLE IF NOT EXISTS lab_bank(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 data TEXT NOT NULL, identity TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lab_trial(
 id INTEGER PRIMARY KEY,
 parent INTEGER NOT NULL REFERENCES wa_revision(id),
 ordinal INTEGER NOT NULL,
 group_name TEXT NOT NULL,
 seed TEXT NOT NULL,
 genome TEXT,
 source_id TEXT,
 result TEXT NOT NULL,
 identity TEXT NOT NULL,
 UNIQUE(parent,ordinal));
"""

class BudgetRunner:
    """Count all isolated requests, not claims made by candidate code."""
    def __init__(self,runner,limit):
        if type(limit) is not int or limit<1:
            raise ValueError("positive execution quota required")
        self.runner,self.limit,self.used=runner,limit,0
    def image_identity(self):
        return self.runner.image_identity()
    def call(self,kind,*args):
        if self.used>=self.limit:
            raise RunError("laboratory execution quota exhausted")
        self.used+=1
        return getattr(self.runner,kind)(*args)
    def app_episode(self,*args):
        return self.call("app_episode",*args)
    def app_propose(self,*args):
        return self.call("app_propose",*args)

@dataclass(frozen=True,slots=True)
class Trial:
    id: int
    parent: int
    ordinal: int
    group: str
    seed: int
    genome: Genome | None
    report: dict

    def data(self):
        return {"parent":self.parent,"ordinal":self.ordinal,"group":self.group,
                "seed":self.seed,"source":None if self.genome is None else self.genome.digest,
                "report":self.report}
    @property
    def identity(self):
        return digest(self.data())

class LabStore(Store):
    def __init__(self,path):
        super().__init__(path)
        self.db.executescript(SCHEMA)

    def initialize_lab(self,bank,image,genome,state,score):
        suite=bank.combined()
        with self.transaction():
            self._assert_parent(None)
            self.db.execute("INSERT INTO wa_config VALUES(1,?,?,?)",
                            (canonical(suite.data()),suite.identity,image))
            self.db.execute("INSERT INTO lab_bank VALUES(1,?,?)",
                            (canonical(bank.data()),bank.identity))
            return self._insert(None,genome,state,"initialize",score)

    def bank(self):
        row=self.db.execute("SELECT * FROM lab_bank WHERE singleton=1").fetchone()
        if row is None:
            raise ValueError("laboratory not initialized")
        bank=Bank.from_data(json.loads(row["data"]))
        if bank.identity!=row["identity"] or bank.combined().identity!=self.config()[0].identity:
            raise ValueError("laboratory bank integrity mismatch")
        return bank

    def trials(self,parent=None):
        if parent is None:
            rows=self.db.execute("SELECT * FROM lab_trial ORDER BY id")
        else:
            rows=self.db.execute("SELECT * FROM lab_trial WHERE parent=? ORDER BY ordinal",(parent,))
        return [self._trial(row) for row in rows]

    def _trial(self,row):
        g=None if row["genome"] is None else Genome.from_data(json.loads(row["genome"]))
        if (None if g is None else g.digest)!=row["source_id"]:
            raise ValueError("trial source integrity mismatch")
        t=Trial(row["id"],row["parent"],row["ordinal"],row["group_name"],int(row["seed"]),
                g,json.loads(row["result"]))
        if t.identity!=row["identity"]:
            raise ValueError("trial report integrity mismatch")
        return t

    def trial(self,trial_id):
        row=self.db.execute("SELECT * FROM lab_trial WHERE id=?",(trial_id,)).fetchone()
        if row is None:
            raise KeyError("trial not found")
        return self._trial(row)

    def record(self,t):
        with self.transaction():
            self._assert_parent(t.parent)
            bank=self.bank()
            _,image=self.config()
            if t.group not in dict(bank.groups):
                raise ValueError("unknown trial group")
            if (t.report.get("bank")!=bank.identity or t.report.get("runtime")!=image or
                    t.report.get("parent_source")!=self.current().genome.digest):
                raise ValueError("trial provenance mismatch")
            next_ordinal=self.db.execute("SELECT COALESCE(MAX(ordinal)+1,0) FROM lab_trial WHERE parent=?",
                                         (t.parent,)).fetchone()[0]
            if t.ordinal!=next_ordinal:
                raise RuntimeError("stale laboratory trial ordinal")
            row=self.db.execute("INSERT INTO lab_trial(parent,ordinal,group_name,seed,genome,source_id,result,identity) VALUES(?,?,?,?,?,?,?,?)",
                (t.parent,t.ordinal,t.group,str(t.seed),None if t.genome is None else t.genome.canonical,
                 None if t.genome is None else t.genome.digest,canonical(t.report),t.identity))
            return row.lastrowid

class Laboratory:
    def __init__(self,store,runner):
        self.store,self.runner=store,runner
        self.application=Application(store,runner)

    def initialize(self,bank,genome):
        from ..wholeapp.contracts import stable_episode
        if self.store.current() is not None:
            raise ValueError("laboratory already initialized")
        baseline=qualify(self.runner,genome,bank.combined())
        state=stable_episode(self.runner,genome,{"mode":"reset","events":[]})["state"]
        rid=self.store.initialize_lab(bank,self.application.image,genome,state,baseline.data())
        return {"revision":rid,"bank":bank.identity,"source":genome.digest,"score":baseline.data()}

    def status(self):
        rev,_=self.application._current()
        bank=self.store.bank()
        trials=self.store.trials(rev.id)
        return {**self.application.status(),"bank":bank.identity,
                "groups":[name for name,_ in bank.groups],"trials":len(trials),
                "qualified":sum(t.report["status"]=="qualified" for t in trials)}

    @staticmethod
    def _rank(trial):
        report=trial.report
        gain=report.get("qualification",{}).get("gain",0)
        q=report.get("qualification",{})
        return (gain,len(q.get("added",[]))+len(q.get("removed",[]))+len(q.get("changed",[])),
                -trial.genome.byte_size if trial.genome is not None else 0,-trial.ordinal)

    def run(self,*,rounds,seed=17,calls=512):
        if type(rounds) is not int or rounds<1 or type(seed) is not int:
            raise ValueError("positive rounds and integer seed required")
        bank=self.store.bank()
        rev,suite=self.application._current()
        meter=BudgetRunner(self.runner,calls)
        app=Application(self.store,meter)
        # Measure competence against the pinned source. Only chosen training
        # data reaches proposals; holdout results stay in the host.
        scores={name:qualify(meter,rev.genome,group) for name,group in bank.groups}
        count={name:0 for name,_ in bank.groups}
        prior=self.store.trials(rev.id)
        known={}
        for t in prior:
            count[t.group]+=1
            if t.genome is not None and t.report["status"] in ("qualified","regressed"):
                known[t.genome.digest]=t
        for ordinal in range(len(prior),len(prior)+rounds):
            if meter.used>=meter.limit:
                break
            if self.store.current().id!=rev.id:
                raise RuntimeError("active source/state changed during campaign")
            # Visit pressure eventually explores every group; ties prefer
            # underperforming groups. This is a fixed bank, not new world invention.
            name,group=min(bank.groups,key=lambda item:(count[item[0]],
                sum(scores[item[0]].holdout)/len(scores[item[0]].holdout),item[0]))
            n=seed_for(seed,"lab-proposal",rev.id,ordinal)
            count[name]+=1
            before=meter.used
            candidate=None
            try:
                candidate=meter.app_propose(rev.genome,{"files":rev.genome.data(),"state":rev.state,
                    "train":[e.data() for e in group.train],
                    "research":{"seed":n,"trial":ordinal,"group":name}})
                if type(candidate) is not Genome:
                    candidate=None
                    raise RunError("invalid source proposal")
                if candidate.digest==rev.genome.digest:
                    report={"status":"unchanged"}
                elif candidate.digest in known:
                    report={"status":"duplicate","original_trial":known[candidate.digest].id}
                else:
                    q=app._qualification(rev,suite,candidate)
                    report={"status":"qualified" if q["no_regression"] else "regressed",
                            "qualification":q}
            except (RunError,ValueError,TypeError,RecursionError) as exc:
                report={"status":"failed","reason":str(exc)[:240]}
            report.update({"calls":meter.used-before,"campaign_calls":meter.used,
                           "call_limit":meter.limit,"runtime":app.image,
                           "bank":bank.identity,"parent_source":rev.genome.digest})
            t=Trial(0,rev.id,ordinal,name,n,candidate,report)
            tid=self.store.record(t)
            t=self.store.trial(tid)
            if candidate is not None and report["status"] in ("qualified","regressed"):
                known[candidate.digest]=t
            yield {"id":tid,**t.data()}
            if meter.used>=meter.limit:
                break

    def leaderboard(self):
        rev,_=self.application._current()
        qualified=[t for t in self.store.trials(rev.id) if t.report["status"]=="qualified"]
        return [{"id":t.id,**t.data()} for t in sorted(qualified,key=self._rank,reverse=True)]

    def inspect(self,tid):
        t=self.store.trial(tid)
        return {"id":tid,**t.data(),"files":None if t.genome is None else t.genome.data()}

    def stage(self,tid):
        # A separate operator action is required to stage an exact trial source.
        # The inherited approve operation independently qualifies it AGAIN.
        t=self.store.trial(tid)
        rev,suite=self.application._current()
        if t.parent!=rev.id or t.genome is None or t.report["status"]!="qualified":
            raise ValueError("not a qualified trial for the current parent")
        report=self.application._qualification(rev,suite,t.genome)
        if not report["no_regression"] or canonical(report)!=canonical(t.report["qualification"]):
            raise RunError("trial qualification changed")
        pid=self.store.stage(rev.id,t.genome,report)
        return {"proposal":pid,"trial":tid,"source":t.genome.digest,
                "status":"awaiting_operator_approval"}
