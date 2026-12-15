import json
import os
import tempfile
import unittest
from pathlib import Path
from fractions import Fraction

from mindevolution.goals import Case,Goal
from mindevolution.pyrewrite import Genome,DockerRunner
from mindevolution.openended.bootstrap import bootstrap
from mindevolution.openended.curriculum import (Curriculum,Task,FAMILIES,make_task,navigation_rollout)
from mindevolution.openended.population import (ArchiveEntry,Evaluation,novelty,select_population,
                                              retain_archive,transfer_candidates)
from mindevolution.openended.meta import compare_learners
from mindevolution.openended.campaign import Campaign,CampaignStore,Config

def affine_task(name,a,b):
    def cases(xs):
        return tuple(Case((x,),a*x+b) for x in xs)
    return Task("affine",1,17,Goal(name,cases((-3,2,5)),cases((-7,8,11))),cases((-13,16,24)))

def fake_genome(a,b,learn=True):
    return Genome.from_data({"agent.py":"# fixture", "policy.py":json.dumps([a,b]),
                             "evolver.py":str(learn)})

class FakeRunner:
    """Controller-only test double; no candidate source execution."""
    def __init__(self):
        self.contexts=[]
    def image_identity(self):
        return "fixture-image"
    def solve(self,g,inputs):
        a,b=json.loads(g.data()["policy.py"])
        return tuple(a*x[0]+b for x in inputs)
    def rewrite(self,g,context):
        self.contexts.append(context)
        if g.data()["evolver.py"]=="False":
            return ()
        (x,y),(u,v)=context["train"][:2]
        if len(x)!=1 or x[0]==u[0]:
            return ()
        a=(v-y)//(u[0]-x[0])
        b=y-a*x[0]
        if abs(a)>10000 or abs(b)>100000:
            return ()
        return (fake_genome(a,b),fake_genome(a,b+1))

class CurriculumTests(unittest.TestCase):
    def test_disjoint_reproducible_tasks_and_seed_namespaces(self):
        cur=Curriculum(23)
        names=set()
        for i in range(24):
            task=cur.next_task()
            self.assertEqual(task,cur.next_task())
            self.assertEqual(task,Task.from_data(task.data()))
            points=[c.inputs for c in task.goal.train+task.goal.holdout+task.external]
            self.assertEqual(len(points),len(set(points)))
            meta=cur.meta_tasks()
            all_keys=[task.key,cur.audit_task().key,*[t.key for t in meta]]
            self.assertEqual(len(all_keys),len(set(all_keys)))
            self.assertTrue(names.isdisjoint(all_keys))
            names.update(all_keys)
            cur=cur.advance(16,16)
        self.assertEqual(cur.levels,(3,)*len(FAMILIES))

    def test_difficulty_not_promoted_without_mastery(self):
        cur=Curriculum(23)
        for i in range(24):
            cur=cur.advance(15,16)
        self.assertEqual(cur.levels,(1,)*len(FAMILIES))

    def test_navigation_complete_trajectories(self):
        def solve(xs):
            return tuple(0 if x<0 else 1 if x>0 else 2 if y<0 else 3 for x,y in xs)
        report=navigation_rollout(solve,3)
        self.assertEqual(report["successes"],48)
        self.assertEqual(report["successful_steps"],168)
        self.assertLess(navigation_rollout(lambda xs:(0,)*len(xs),3)["successes"],48)

    def test_bootstrap_source_parses(self):
        for strategy in ("beam","predicates","conditional"):
            for name,source in bootstrap(strategy).files:
                compile(source,name,"exec")

class SelectionTests(unittest.TestCase):
    def test_novelty_and_selection(self):
        self.assertEqual(novelty((1,2),[(1,3),(4,5)]),Fraction(3,4))
        gs=[fake_genome(i,0) for i in range(3)]
        e0=Evaluation(gs[0],(1,2),(1,2),(0,0),(0,0))
        e1=Evaluation(gs[1],(1,2),(1,3),(0,0),(0,1))
        e2=Evaluation(gs[2],(8,9),(8,9),(7,7),(7,7))
        self.assertEqual(select_population((e0,e1,e2),2),(e0,e2))

    def test_archive_niches_and_module_transfer(self):
        base=fake_genome(0,0,False)
        a=ArchiveEntry("a","affine",1,fake_genome(2,1),16,16,0)
        b=ArchiveEntry("b","affine",1,fake_genome(3,1),15,16,1)
        c=ArchiveEntry("c","distance",1,fake_genome(-2,1),12,16,2)
        archive=retain_archive((a,b,c))
        self.assertEqual(set(x.task for x in archive),{"a","c"})
        transferred=transfer_candidates(base,archive,"affine")
        self.assertIn(a.genome,transferred)
        self.assertIn(c.genome,transferred)
        self.assertTrue(any(g.data()["policy.py"]==a.genome.data()["policy.py"] and
                            g.data()["evolver.py"]=="False" for g in transferred))

class ControllerTests(unittest.TestCase):
    def test_meta_accepts_improvement_and_rejects_equal(self):
        runner=FakeRunner()
        a,b=fake_genome(0,0,False),fake_genome(0,0,True)
        tasks=(affine_task("first",2,3),affine_task("second",-3,1))
        result=compare_learners(runner,a,b,tasks,budget=128,seed=8)
        self.assertTrue(result["accepted"],result)
        self.assertGreater(result["challenger_gain"],result["incumbent_gain"])
        self.assertFalse(compare_learners(runner,b,b,tasks,budget=128,seed=8)["accepted"])
        for context in runner.contexts:
            self.assertNotIn("holdout",context)
            self.assertNotIn("external",context)
            self.assertNotIn("holdout",context["train_score"])
            self.assertEqual(context["goal"],"current-task")

    def test_campaign_checkpoint_resume_transfer_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"campaign.db"
            runner=FakeRunner()
            with CampaignStore(path) as store:
                agent=Campaign(store,runner)
                start=agent.initialize(seed=7,config=Config(2,128,2,1,6),genome=fake_genome(0,0))
                first=agent.step()
                self.assertEqual(first["external"]["correct"],16)
                self.assertGreaterEqual(len(first["selected"]),2)
                self.assertTrue(first["ancestry"])
                self.assertEqual(len(agent.status()["archive"]),1)
                before=agent.status()
            with CampaignStore(path) as store:
                agent=Campaign(store,runner)
                self.assertEqual(agent.status(),before)
                second=agent.step()
                self.assertEqual(second["family"],"polynomial")
                self.assertTrue(second["transfer_candidates"])
                self.assertEqual(agent.status()["generation"],2)
                self.assertEqual(store.rollback(),first["checkpoint"])
                self.assertEqual(agent.status(),before)
                self.assertEqual(store.rollback(),start["checkpoint"])
                self.assertEqual(len(store.history()),3)

@unittest.skipUnless(os.environ.get("MINDEVOLUTION_OPENENDED_DOCKER_TESTS")=="1","Docker integration is opt-in")
class DockerIntegrationTests(unittest.TestCase):
    def test_real_meta_gain_with_equal_initial_solver(self):
        # Controlled comparison: the challenger infers an affine rule from
        # training, while the incumbent produces no children.
        common="def solve(x): return 0\n"
        weak=Genome.from_data({"agent.py":common+"def rewrite(context): return []\n"})
        strong=Genome.from_data({"agent.py":common+"""
def rewrite(context):
    (x,y),(u,v)=context["train"][:2]
    a=(v-y)//(u[0]-x[0])
    b=y-a*x[0]
    source=f"def solve(x): return {a}*x[0]+({b})\\ndef rewrite(context): return []\\n"
    return [{"agent.py":source}]
"""})
        result=compare_learners(DockerRunner(timeout=20),weak,strong,
                                (affine_task("fresh-a",2,3),affine_task("fresh-b",-3,1)),
                                budget=128,seed=11,limit=1)
        self.assertTrue(result["accepted"],result)
        self.assertEqual(result["incumbent_gain"],0)
        self.assertEqual(result["challenger_gain"],6)

    def test_actual_population_and_source_rewriting(self):
        with CampaignStore(":memory:") as store:
            campaign=Campaign(store,DockerRunner(timeout=20))
            campaign.initialize(seed=17,config=Config(2,5000,1,1,6))
            first=campaign.step()
            self.assertTrue(first["external_valid"],first)
            self.assertEqual(first["external"]["correct"],16)
            self.assertTrue(first["ancestry"])
            self.assertGreaterEqual(len(first["selected"]),2)
            self.assertIsNotNone(first["meta"])
            self.assertEqual(campaign.status()["generation"],1)
            self.assertTrue(campaign.status()["archive"])
