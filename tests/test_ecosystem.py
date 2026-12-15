import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mindevolution.ecosystem.bootstrap import initial_worlds,solver,teacher
from mindevolution.ecosystem.campaign import Config,Ecosystem,State,Store,splits
from mindevolution.ecosystem.evaluation import Meter,BudgetExhausted,paired_meta,distance
from mindevolution.ecosystem.laws import Challenge,LawError,evaluate,shortest_path,winning_move,canonical
from mindevolution.ecosystem.memory import Discovery,donors
from mindevolution.pyrewrite.genome import Genome
from mindevolution.pyrewrite.runner import DockerRunner,RunError

def affine(n):
    return Challenge.from_data({"schema":["int",-1000,1000],
                               "rule":["add",["input"],["literal",n]]})

def fixture_genome(n=None,learn=True):
    return Genome.from_data({"agent.py":"# controlled fixture",
                             "policy.py":repr(n),"learner.py":repr(learn)})

class FixtureRunner:
    """Controller fixture, not evidence of real source execution."""
    def image_identity(self): return "fixture-runtime"
    def json_solve(self,g,inputs):
        v=g.data()["policy.py"]
        if v=="None": return (None,)*len(inputs)
        return tuple(x+int(v) if type(x) is int else None for x in inputs)
    def rewrite(self,g,context):
        assert set(context)=={"files","goal","train","search_budget","seed"}
        assert context["goal"]=="current-task"
        if g.data()["learner.py"]=="False": return ()
        rows=context["train"]
        if all(type(x) is int and type(y) is int for x,y in rows):
            offsets={y-x for x,y in rows}
            if len(offsets)==1:
                return (fixture_genome(offsets.pop()),)
        return ()
    def invent(self,g,context):
        assert set(context)=={"files","worlds","seed","proposal_limit"}
        return {"challenges":[affine(3).data()],"offspring":[]}

class LawTests(unittest.TestCase):
    def test_composition(self):
        self.assertEqual(evaluate(["fold",["input"],["literal",0],
                         ["add",["var","acc"],["mul",["var","item"],["var","item"]]]],
                         [1,2,3]),14)
        self.assertEqual(evaluate(["map",["input"],["record",{"v":["var","item"],
                         "double":["mul",["var","item"],["literal",2]]}]], [2,3]),
                         [{"v":2,"double":4},{"v":3,"double":6}])
        self.assertEqual(evaluate(["iterate",["input"],["literal",4],
                         ["add",["var","state"],["literal",2]]],3),11)
        self.assertEqual(evaluate(["reverse",["input"]],"abcdef"),"fedcba")
        self.assertEqual(evaluate(["add",["input"],["literal",0.5]],2.5),3.0)
    def test_graph_game(self):
        g={"edges":[[1,2],[3],[3],[]],"start":0,"goal":3}
        self.assertEqual(shortest_path(g),[0,1,3])
        self.assertEqual(winning_move(g),-1)
        self.assertEqual(winning_move({**g,"start":1}),3)
        with self.assertRaises(LawError):
            winning_move({"edges":[[1],[0]],"start":0,"goal":1})
    def test_malformed_and_resource_limits(self):
        with self.assertRaises(LawError): evaluate(["exec",["literal","no"]],0)
        with self.assertRaises(LawError): evaluate(["iterate",["input"],["literal",999],["var","state"]],0)
        with self.assertRaises(LawError): evaluate(["add",["input"],["literal",1]],10**12)
        with self.assertRaises(LawError): evaluate(["fold",["input"],["literal",0],["var","acc"]],[1]*30,fuel=4)
        with self.assertRaises(LawError): Challenge.from_data({"schema":["int",0,100],"rule":["input"]}).cases(7,12)
        with self.assertRaises(LawError): Challenge.from_data({"schema":["int",0,100],"rule":["literal",1]}).cases(7,12)
    def test_seed_worlds_and_disjoint_evidence(self):
        for w in initial_worlds():
            rows=w.cases(123,12)
            self.assertEqual(rows,w.cases(123,12))
            self.assertEqual(len({canonical(x) for x,_ in rows}),12)
            self.assertEqual(w,Challenge.from_data(w.data()))
        a=affine(2)
        first=a.cases(3,12)
        second=a.cases(4,12,exclude=tuple(x for x,_ in first))
        self.assertFalse({x for x,_ in first}&{x for x,_ in second})
    def test_structural_distance(self):
        self.assertEqual(distance({"a":[1,2]},{"a":[1,2]}),0)
        self.assertGreater(distance({"a":[1,2]},{"a":[1,3]}),0)

class ControllerTests(unittest.TestCase):
    def test_configuration_and_budget(self):
        self.assertGreater(Config(calls=1000).capacity,8)
        with self.assertRaises(ValueError): Config(proposals=-3)
        m=Meter(FixtureRunner(),1)
        m.solve(fixture_genome(),(1,))
        with self.assertRaises(BudgetExhausted): m.solve(fixture_genome(),(1,))
        self.assertEqual(m.used,1)
    def test_meta_distinguishes_learning_from_fitness(self):
        task=splits(affine(3),42,4)
        result=paired_meta(Meter(FixtureRunner(),32),fixture_genome(learn=False),
                           fixture_genome(),task,seed=8,budget=128,limit=1)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["challenger"]["gain"],4)
        self.assertEqual(result["incumbent"]["gain"],0)
    def test_memory_composition(self):
        learned=fixture_genome(2)
        result=donors(fixture_genome(),(Discovery(affine(2),learned,0),),2)
        self.assertIn(learned,result)
        self.assertTrue(any(any(k.startswith("memory_") for k,_ in g.files) for g in result))
    def test_transactional_coevolution(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"state.db"
            with Store(path) as store:
                e=Ecosystem(store,FixtureRunner())
                e.initialize(config=Config(calls=64,samples=4,search=128,memory=8,
                             initial_population=1,proposals=1),solvers=(fixture_genome(),),
                             teachers=(teacher(),),worlds=(affine(1),affine(2)))
                row=e.step()
                self.assertEqual(row["world_id"],affine(3).id)
                self.assertEqual(row["external"]["correct"],4)
                self.assertEqual(row["teacher_reward"],5)
                self.assertEqual(row["novel_worlds"],1)
                self.assertEqual(row["archive"],1)
                self.assertLessEqual(row["calls"],row["call_limit"])
                checkpoint,state=store.current()
                self.assertEqual(State.from_data(state.data()),state)
                self.assertEqual(state.generation,1)
                with self.assertRaises(RuntimeError): store.commit(None,state,{})
            with Store(path) as store:
                e=Ecosystem(store,FixtureRunner())
                self.assertEqual(e.status()["generation"],1)
                row=e.step()
                self.assertTrue(row["transfers"])
                self.assertEqual(e.status()["generation"],2)
                self.assertEqual(store.rollback(),checkpoint)
                self.assertEqual(e.status()["generation"],1)

@unittest.skipUnless(os.environ.get("MIND_DOCKER_TESTS")=="1","requires Docker")
class RealSourceTests(unittest.TestCase):
    def setUp(self):
        self.runner=DockerRunner(timeout=15)
    def test_teacher_invents_and_rewrites(self):
        original=teacher("recombine")
        context={"files":original.data(),"worlds":[w.data() for w in initial_worlds()],
                 "seed":17,"proposal_limit":2}
        result=self.runner.invent(original,context)
        self.assertEqual(len(result["challenges"]),2)
        for data in result["challenges"]:
            self.assertEqual(len(Challenge.from_data(data).cases(99,6)),6)
        child=Genome.from_data(result["offspring"][0])
        self.assertNotEqual(child.digest,original.digest)
        self.assertIn("REVISION = 1",child.data()["agent.py"])
        next_result=self.runner.invent(child,{**context,"files":child.data()})
        self.assertNotEqual(Genome.from_data(next_result["offspring"][0]).digest,child.digest)
    def test_structured_real_learning(self):
        g=solver()
        rows=(("abc","cba"),("hello","olleh"),("xyz","zyx"),("aab","baa"))
        m=Meter(self.runner,12)
        children=m.propose(g,rows,seed=8,budget=2000,limit=2)
        self.assertTrue(children)
        self.assertTrue(any(self.runner.json_solve(c,("abcdef","xyzz"))==("fedcba","zzyx")
                            for c in children))
    def test_callable_discovery(self):
        base=solver()
        donor=Genome.from_data({"agent.py":"from policy import solve\ndef rewrite(context): return []\n",
                                "policy.py":"def solve(x): return x**5+37\n"})
        entries=(Discovery(affine(2),donor,0),)
        carriers=[g for g in donors(base,entries,2) if any(k.startswith("memory_") for k,_ in g.files)]
        self.assertEqual(len(carriers),1)
        rows=tuple((x,[x**5+37,x]) for x in (2,3,4,5))
        children=Meter(self.runner,12).propose(carriers[0],rows,seed=3,budget=3000,limit=2)
        self.assertTrue(any(self.runner.json_solve(c,(6,7))==([6**5+37,6],[7**5+37,7])
                            for c in children))

if __name__=="__main__":
    unittest.main()
