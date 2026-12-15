import json
import os
import tempfile
import unittest
from pathlib import Path
from mindevolution.goals import Case,Goal
from mindevolution.pyrewrite import Genome,Registry,PythonAgent,DockerRunner,RunError
from mindevolution.pyrewrite.seed import seed_genome

GOAL = Goal("double",(Case((1,),2),Case((-2,),-4),Case((5,),10)),
                     (Case((7,),14),Case((-9,),-18),Case((0,),0)))

def bundle(source):
    return Genome.from_data({"agent.py":source})

def scalar(k):
    return bundle(f"def solve(x): return x[0]*{k}\ndef rewrite(context): return []\n")

class FakeRunner:
    """Trusted test double; never executes candidate source on host."""
    def __init__(self):
        self.outputs = {scalar(k).digest:k for k in (0,1,2,3)}
        self.next = (scalar(1),)
        self.context = None
    def image_identity(self):
        return "fake-image"
    def solve(self,g,inputs):
        return tuple(self.outputs[g.digest]*x[0] for x in inputs)
    def rewrite(self,g,context):
        self.context = context
        return self.next

class GenomeTests(unittest.TestCase):
    def test_paths_and_digest(self):
        g = Genome.from_data({"agent.py":"pass","pkg/__init__.py":"pass"})
        self.assertEqual(g,Genome.from_data(json.loads(g.canonical)))
        self.assertEqual(g.digest,Genome.from_data(dict(reversed(g.files))).digest)
        for path in ("../escape.py","/tmp/x.py","x.txt","a/../../x.py","a\\b.py"):
            with self.subTest(path=path),self.assertRaises(ValueError):
                Genome.from_data({"agent.py":"pass",path:"pass"})
        with self.assertRaises(ValueError):
            Genome.from_data({"agent.py":"a"*70000})

    def test_seed_valid_python(self):
        for path,source in seed_genome().files:
            compile(source,path,"exec")

class ControllerTests(unittest.TestCase):
    def test_promotion_no_leakage_persistence_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"mind.db"
            runner = FakeRunner()
            with Registry(path) as registry:
                agent = PythonAgent(registry,runner)
                baseline = agent.register(GOAL,scalar(0))["revision"]
                first = agent.evolve("double")
                self.assertTrue(first["accepted"])
                self.assertNotIn("holdout",runner.context)
                self.assertNotIn("holdout",runner.context["train_score"])
                self.assertEqual(runner.context["train"],GOAL.data()["train"])
                runner.next = (scalar(2),)
                self.assertTrue(agent.evolve("double")["accepted"])
                self.assertFalse(agent.propose("double",scalar(3))["accepted"])
                self.assertEqual(agent.act("double",(31,)),62)
            with Registry(path) as registry:
                agent = PythonAgent(registry,runner)
                self.assertEqual(agent.act("double",(31,)),62)
                registry.rollback("double")
                self.assertEqual(agent.act("double",(31,)),31)
                self.assertEqual(registry.rollback("double"),baseline)
                self.assertEqual(agent.act("double",(31,)),0)
                self.assertEqual([e["kind"] for e in registry.history("double")],
                                 ["register","promote","promote","reject","rollback","rollback"])

    def test_stale_revision(self):
        with Registry(":memory:") as registry:
            agent = PythonAgent(registry,FakeRunner())
            agent.register(GOAL,scalar(0))
            stale = registry.snapshot("double")
            agent.evolve("double")
            with self.assertRaises(RuntimeError):
                registry._decide(stale,None,{},{})

@unittest.skipUnless(os.environ.get("MINDEVOLUTION_DOCKER_TESTS")=="1","Docker integration is opt-in")
class DockerTests(unittest.TestCase):
    def setUp(self):
        self.runner = DockerRunner(timeout=20)

    def test_bootstrap_rewrites_solver_and_rewriter(self):
        with Registry(":memory:") as registry:
            agent = PythonAgent(registry,self.runner)
            before = agent.register(GOAL)
            result = agent.evolve("double",search_budget=5000)
            self.assertTrue(result["accepted"],result)
            self.assertIn("policy.py",result["changed_modules"])
            self.assertIn("evolver.py",result["changed_modules"])
            self.assertNotEqual(before["digest"],result["state"]["digest"])
            self.assertEqual(agent.act("double",(113,)),226)
            self.assertIn("LEVEL = 2",registry.snapshot("double").genome.data()["evolver.py"])

    def test_two_generations_replace_entrypoint_and_modules(self):
        final = {"agent.py": "from model import solve\ndef rewrite(context): return []\n",
                 "model.py": "class Calculator:\n    def apply(self,x):\n        return sum(x[0] for _ in range(2))\ndef solve(x): return Calculator().apply(x)\n"}
        middle = {"agent.py":"def solve(x): return x[0]\ndef rewrite(context): return ["+repr(final)+"]\n",
                  "temporary.py":"VALUE=1\n"}
        initial = bundle("def solve(x): return 0\ndef rewrite(context): return ["+repr(middle)+"]\n")
        with Registry(":memory:") as registry:
            agent = PythonAgent(registry,self.runner)
            agent.register(GOAL,initial)
            first = agent.evolve("double")
            self.assertTrue(first["accepted"],first)
            self.assertEqual(agent.act("double",(13,)),13)
            second = agent.evolve("double")
            self.assertTrue(second["accepted"],second)
            self.assertEqual(set(second["changed_modules"]),{"agent.py","model.py","temporary.py"})
            self.assertEqual(agent.act("double",(13,)),26)
            registry.rollback("double")
            self.assertEqual(agent.act("double",(13,)),13)

    def test_runtime_constraints(self):
        g = bundle("""
import os
from pathlib import Path
def solve(x):
    assert os.getuid() != 0
    assert not Path('/var/run/docker.sock').exists()
    assert not Path('/run/docker.sock').exists()
    assert set(os.listdir('/sys/class/net')) == {'lo'}
    try:
        Path('/root-test').write_text('test')
    except OSError:
        return x[0]
    raise AssertionError('root filesystem unexpectedly writable')
def rewrite(context): return []
""")
        self.assertEqual(self.runner.solve(g,((42,),)),(42,))

    def test_timeout_and_invalid_result(self):
        g = bundle("def solve(x):\n    while True: pass\ndef rewrite(context): return []\n")
        with self.assertRaises(RunError):
            DockerRunner(timeout=3).solve(g,((1,),))
        bad = bundle("def solve(x): return 'wrong'\ndef rewrite(context): return []\n")
        with self.assertRaises(RunError):
            self.runner.solve(bad,((1,),))
