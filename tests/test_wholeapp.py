import json
import os
import tempfile
import unittest
from pathlib import Path
from mindevolution.pyrewrite import Genome,DockerRunner,RunError
from mindevolution.wholeapp.bootstrap import seed_genome,demo_suite
from mindevolution.wholeapp.contracts import Suite,qualify,stable_episode
from mindevolution.wholeapp.controller import Application,Store

def fixture(mode):
    return Genome.from_data({"agent.py":"# "+mode})

class FakeRunner:
    """Controller-only test double. No generated source is executed on host."""
    def __init__(self):
        self.candidate=fixture("v2")
        self.last_context=None
    def image_identity(self):
        return "fixture-image"
    def app_propose(self,g,context):
        self.last_context=context
        return self.candidate
    def app_episode(self,g,request):
        v2=g==fixture("v2")
        broken=g==fixture("bad")
        key="records" if v2 else "items"
        if request["mode"]=="reset":
            items={}
        else:
            old=request["state"]
            items=dict(old.get("records",old.get("items",{})))
        out=[]
        for event in request["events"]:
            op=event["op"]
            if op=="put":
                items[event["key"]]=event["value"]
                out.append(not broken)
            elif op=="get":
                out.append(items.get(event["key"]))
            elif op=="compute":
                out.append(sum(event["values"]) if v2 else 0)
        return {"state":{key:items},"outputs":out}

class ContractTests(unittest.TestCase):
    def test_suite_disjointness_and_score(self):
        suite=demo_suite()
        self.assertEqual(Suite.from_data(suite.data()),suite)
        bad=suite.data()
        bad["audit"]=bad["train"]
        with self.assertRaises(ValueError):
            Suite.from_data(bad)
        old=qualify(FakeRunner(),fixture("v1"),suite)
        new=qualify(FakeRunner(),fixture("v2"),suite)
        self.assertTrue(new.no_regression(old))
        self.assertEqual(sum(new.mask)-sum(old.mask),4)
        self.assertEqual(sum(new.mask),11)

    def test_state_nondeterminism_rejected(self):
        class Unstable(FakeRunner):
            calls=0
            def app_episode(self,g,request):
                self.calls+=1
                return {"state":self.calls,"outputs":[]}
        with self.assertRaises(RunError):
            stable_episode(Unstable(),fixture("v1"),{"mode":"reset","events":[]})

    def test_bootstrap_source_syntax(self):
        for name,source in seed_genome().files:
            compile(source,name,"exec")

class ControllerTests(unittest.TestCase):
    def test_review_activation_and_rollback(self):
        runner=FakeRunner()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"app.db"
            with Store(path) as store:
                app=Application(store,runner)
                app.initialize(demo_suite(),fixture("v1"))
                live=app.act({"op":"put","key":"keep","value":{"n":9}})
                report=app.propose()
                self.assertEqual(report["status"],"awaiting_operator_approval")
                self.assertEqual(app.status()["source"],fixture("v1").digest)
                self.assertEqual(set(runner.last_context),{"files","state","train"})
                self.assertEqual(app.inspect(report["proposal"])["source"],fixture("v2").digest)
                with self.assertRaises(ValueError):
                    app.approve(report["proposal"],"incorrect")
                result=app.approve(report["proposal"],report["source"])
                self.assertEqual(result["status"],"activated")
                self.assertEqual(result["gain"],4)
                self.assertEqual(app.status()["state"],{"records":{"keep":{"n":9}}})
                self.assertEqual(store.rollback(),live["revision"])
                self.assertEqual(app.status()["source"],fixture("v1").digest)
            with Store(path) as store:
                app=Application(store,runner)
                self.assertEqual(app.status()["state"],{"items":{"keep":{"n":9}}})

    def test_stale_proposal_rejected(self):
        with Store(":memory:") as store:
            app=Application(store,FakeRunner())
            app.initialize(demo_suite(),fixture("v1"))
            p=app.propose()
            app.act({"op":"put","key":"new","value":1})
            with self.assertRaises(ValueError):
                app.approve(p["proposal"],p["source"])

    def test_regression_rejected(self):
        runner=FakeRunner()
        runner.candidate=fixture("bad")
        with Store(":memory:") as store:
            app=Application(store,runner)
            app.initialize(demo_suite(),fixture("v1"))
            p=app.propose()
            self.assertEqual(p["status"],"rejected")
            self.assertFalse(p["no_regression"])
            self.assertEqual(app.status()["source"],fixture("v1").digest)

    def test_requalification_not_cached(self):
        runner=FakeRunner()
        with Store(":memory:") as store:
            app=Application(store,runner)
            app.initialize(demo_suite(),fixture("v1"))
            p=app.propose()
            old=runner.app_episode
            def broken(g,req):
                result=old(g,req)
                if g==fixture("v2"):
                    result["outputs"]=[None]*len(req["events"])
                return result
            runner.app_episode=broken
            with self.assertRaises(RunError):
                app.approve(p["proposal"],p["source"])
            self.assertEqual(app.status()["source"],fixture("v1").digest)

@unittest.skipUnless(os.environ.get("MIND_WHOLEAPP_DOCKER_TESTS")=="1","requires Docker")
class RealSourceTests(unittest.TestCase):
    def test_whole_architecture_rewrite_and_persistent_memory(self):
        with Store(":memory:") as store:
            app=Application(store,DockerRunner(timeout=15))
            baseline=app.initialize(demo_suite(),seed_genome())
            self.assertEqual(baseline["score"]["audit"]["correct"],3)
            live=app.act({"op":"put","key":"persist","value":[7,9]})
            p=app.propose()
            self.assertEqual(p["status"],"awaiting_operator_approval",p)
            self.assertEqual(p["gain"],4)
            self.assertEqual(set(p["changed"]),{"agent.py","evaluator.py","evolver.py","memory.py","policy.py"})
            self.assertEqual(p["added"],["router.py"])
            self.assertEqual(p["removed"],["scheduler.py"])
            self.assertEqual(app.status()["source"],baseline["source"])
            approved=app.approve(p["proposal"],p["source"])
            self.assertEqual(approved["new"]["audit"]["correct"],4)
            self.assertEqual(app.status()["state"],{"records":{"persist":[7,9]},"version":2})
            self.assertEqual(app.act({"op":"get","key":"persist"})["output"],[7,9])
            self.assertEqual(app.act({"op":"compute","values":[7,8,9]})["output"],24)
            # The replacement rewriter actually executes; it need not propose
            # another change once the current suite is solved.
            self.assertEqual(app.propose()["status"],"unchanged")
            self.assertGreater(app.status()["revision"],live["revision"])
