import os
import tempfile
import unittest
from pathlib import Path

from mindevolution.lab.bank import Bank,demo_bank,world_group
from mindevolution.lab.bootstrap import seed_genome
from mindevolution.lab.controller import Laboratory,LabStore,BudgetRunner
from mindevolution.programmable.world import ApprovedWorld
from mindevolution.pyrewrite import Genome,DockerRunner,RunError

def genome(version):
    return Genome.from_data({"agent.py":"# "+version})

class FixtureRunner:
    """Controller-only fixture; real source execution is tested separately."""
    def __init__(self):
        self.parents=[]
        self.contexts=[]
        self.candidate=genome("new")
    def image_identity(self): return "fixture-runtime"
    def app_propose(self,g,context):
        self.parents.append(g.digest)
        self.contexts.append(context)
        return self.candidate
    def app_episode(self,g,request):
        is_new=g==genome("new")
        broken=g==genome("bad")
        key="records" if is_new else "items"
        if request["mode"]=="reset":
            state={}
        else:
            old=request["state"]
            state=dict(old.get("records",old.get("items",{})))
        outputs=[]
        for event in request["events"]:
            op=event["op"]
            if op=="put":
                state[event["key"]]=event["value"]
                outputs.append(not broken)
            elif op=="get":
                outputs.append(state.get(event["key"]))
            elif op=="compute":
                outputs.append(sum(event["values"]) if is_new else 0)
        return {"state":{key:state},"outputs":outputs}

class LabTests(unittest.TestCase):
    def test_bank_roundtrip_and_cross_group_leakage(self):
        bank=demo_bank()
        self.assertEqual(Bank.from_data(bank.data()),bank)
        with self.assertRaises(ValueError):
            Bank.from_data({"first":bank.groups[0][1].data(),"second":bank.groups[0][1].data()})

    def test_batch_never_activates_or_uses_unreviewed_parent(self):
        runner=FixtureRunner()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"lab.db"
            with LabStore(path) as store:
                lab=Laboratory(store,runner)
                start=lab.initialize(demo_bank(),genome("old"))
                rows=list(lab.run(rounds=3,calls=100))
                self.assertEqual([x["report"]["status"] for x in rows],
                                 ["qualified","duplicate","duplicate"])
                self.assertEqual(set(runner.parents),{genome("old").digest})
                self.assertEqual(lab.status()["revision"],start["revision"])
                self.assertEqual(len(lab.leaderboard()),1)
                self.assertEqual(len({x["group"] for x in rows}),2)
                for context in runner.contexts:
                    self.assertEqual(set(context),{"files","state","train","research"})
                    self.assertNotIn("holdout",context)
                    self.assertNotIn("audit",context)
                self.assertEqual(lab.inspect(rows[0]["id"])["files"],genome("new").data())
                pending=lab.stage(rows[0]["id"])
                self.assertEqual(lab.status()["source"],genome("old").digest)
                with self.assertRaises(ValueError):
                    lab.application.approve(pending["proposal"],"wrong-digest")
                activated=lab.application.approve(pending["proposal"],pending["source"])
                self.assertEqual(activated["status"],"activated")
                next_rows=list(lab.run(rounds=1,calls=100))
                self.assertEqual(next_rows[0]["report"]["status"],"unchanged")
                self.assertEqual(runner.parents[-1],genome("new").digest)
                self.assertEqual(store.rollback(),start["revision"])
            with LabStore(path) as store:
                lab=Laboratory(store,runner)
                self.assertEqual(lab.status()["source"],genome("old").digest)
                self.assertEqual(len(store.trials()),4)

    def test_regression_and_budget(self):
        runner=FixtureRunner()
        runner.candidate=genome("bad")
        with LabStore(":memory:") as store:
            lab=Laboratory(store,runner)
            lab.initialize(demo_bank(),genome("old"))
            result=list(lab.run(rounds=1,calls=100))[0]
            self.assertEqual(result["report"]["status"],"regressed")
            self.assertEqual(lab.leaderboard(),[])
            with self.assertRaises(ValueError): lab.stage(result["id"])
            row=list(lab.run(rounds=5,calls=13))
            self.assertEqual(len(row),1)
            self.assertEqual(row[0]["report"]["status"],"duplicate")
            self.assertLessEqual(row[0]["report"]["campaign_calls"],13)

    def test_stale_trial_rejected(self):
        with LabStore(":memory:") as store:
            lab=Laboratory(store,FixtureRunner())
            lab.initialize(demo_bank(),genome("old"))
            row=list(lab.run(rounds=1,calls=100))[0]
            lab.application.act({"op":"put","key":"keep","value":2})
            with self.assertRaises(ValueError): lab.stage(row["id"])

    def test_quota_and_bootstrap_syntax(self):
        runner=BudgetRunner(FixtureRunner(),1)
        runner.app_episode(genome("old"),{"mode":"reset","events":[]})
        with self.assertRaises(RunError):
            runner.app_episode(genome("old"),{"mode":"reset","events":[]})
        self.assertEqual(runner.used,1)
        for name,source in seed_genome().files:
            compile(source,name,"exec")

    def test_world_adapter(self):
        class Ref:
            def image_identity(self): return "fixture-runtime"
            def world_sample(self,g,seed,count): return tuple(range(10,10+count))
            def world_answer(self,g,inputs): return tuple(x*x for x in inputs)
        approved=ApprovedWorld.from_data({"reference":{"agent.py":"# reference fixture"},
                                          "fixtures":[[2,4],[3,9]]})
        suite=world_group(Ref(),approved,samples=2,operation="custom",field="input")
        self.assertEqual(suite.train[0].data(),{"events":[{"op":"custom","input":10}],"expected":[100]})
        self.assertEqual(len(suite.audit),2)

@unittest.skipUnless(os.environ.get("MIND_LAB_DOCKER_TESTS")=="1","requires Docker")
class RealLabTests(unittest.TestCase):
    def test_two_architecture_alternatives_and_explicit_review(self):
        with LabStore(":memory:") as store:
            lab=Laboratory(store,DockerRunner(timeout=15))
            baseline=lab.initialize(demo_bank(),seed_genome())
            rows=list(lab.run(rounds=2,calls=120))
            self.assertEqual(len(rows),2)
            self.assertTrue(all(x["report"]["status"]=="qualified" for x in rows),rows)
            self.assertEqual(len({x["source"] for x in rows}),2)
            self.assertTrue(all(x["report"]["qualification"]["gain"]==7 for x in rows))
            self.assertEqual(lab.status()["source"],baseline["source"])
            self.assertEqual(len(lab.leaderboard()),2)
            pending=lab.stage(rows[1]["id"])
            result=lab.application.approve(pending["proposal"],pending["source"])
            self.assertEqual(result["status"],"activated")
            self.assertEqual(lab.application.act({"op":"compute","values":[7,11,13]})["output"],31)
