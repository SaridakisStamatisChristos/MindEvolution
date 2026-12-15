import json
import os
import unittest
from pathlib import Path
from mindevolution.programmable import ApprovedWorld,build_suite,assess
from mindevolution.pyrewrite import Genome,DockerRunner,RunError

def approved():
    return ApprovedWorld.from_data({"reference":{"agent.py":"# fixture only"},
                                    "fixtures":[[0,0],[1,1]]})

class FixtureRunner:
    """No candidate source runs in this test double."""
    def image_identity(self):
        return "fixture-image"
    def world_sample(self,g,seed,count):
        return tuple(range(2,2+count))
    def world_answer(self,g,inputs):
        return tuple(x*x for x in inputs)
    def json_solve(self,g,inputs):
        return tuple(x*x if g.data()["agent.py"]=="# correct" else 0 for x in inputs)

class Tests(unittest.TestCase):
    def test_splits_and_evaluation(self):
        runner=FixtureRunner()
        suite=build_suite(runner,approved(),count=4)
        points=[x for group in (suite.train,suite.holdout,suite.audit) for x,y in group]
        self.assertEqual(len(set(points)),12)
        self.assertEqual(suite.identity,build_suite(runner,approved(),count=4).identity)
        correct=Genome.from_data({"agent.py":"# correct"})
        incorrect=Genome.from_data({"agent.py":"# incorrect"})
        self.assertEqual(assess(runner,correct,suite)["audit"],{"correct":4,"total":4})
        self.assertEqual(assess(runner,incorrect,suite)["audit"]["correct"],0)

    def test_reference_disagreement(self):
        class Wrong(FixtureRunner):
            def world_answer(self,g,inputs): return (42,)*len(inputs)
        with self.assertRaises(RunError): build_suite(Wrong(),approved(),count=4)

    def test_overlap_rejected(self):
        class Duplicate(FixtureRunner):
            def world_sample(self,g,seed,count): return (2,)*count
        class Overlap(FixtureRunner):
            def world_sample(self,g,seed,count): return tuple(range(count))
        for runner in (Duplicate(),Overlap()):
            with self.assertRaises(RunError): build_suite(runner,approved(),count=4)

    def test_nondeterminism_rejected(self):
        class Unstable(FixtureRunner):
            def __init__(self): self.i=0
            def world_sample(self,g,seed,count):
                self.i+=1
                return tuple(range(10*self.i,10*self.i+count))
        class Ordered(FixtureRunner):
            def json_solve(self,g,inputs): return tuple(range(len(inputs)))
        with self.assertRaises(RunError): build_suite(Unstable(),approved(),count=4)
        with self.assertRaises(RunError):
            assess(Ordered(),Genome.from_data({"agent.py":"# candidate"}),build_suite(FixtureRunner(),approved(),count=4))

    def test_reference_and_runtime_identity(self):
        with self.assertRaises(ValueError):
            ApprovedWorld.from_data({"reference":{"agent.py":"pass"},"fixtures":[]})
        with self.assertRaises(ValueError):
            ApprovedWorld.from_data({"reference":{"agent.py":"pass"},"fixtures":[[0,0],[0,1]]})
        class Other(FixtureRunner):
            def image_identity(self): return "different-image"
        with self.assertRaises(RunError):
            assess(Other(),Genome.from_data({"agent.py":"pass"}),build_suite(FixtureRunner(),approved(),count=4))

@unittest.skipUnless(os.environ.get("MIND_PROGRAMMABLE_DOCKER_TESTS")=="1","requires Docker")
class RealPythonTests(unittest.TestCase):
    def test_reference_and_candidate_in_separate_containers(self):
        root=Path(__file__).resolve().parents[1]
        world=ApprovedWorld.from_data(json.loads((root/"examples/programmable-world.json").read_text()))
        solver=Genome.from_data(json.loads((root/"examples/programmable-solver.json").read_text()))
        runner=DockerRunner(timeout=15)
        suite=build_suite(runner,world,count=4)
        result=assess(runner,solver,suite)
        self.assertEqual(result["audit"],{"correct":4,"total":4})
        bad=Genome.from_data({"agent.py":"def solve(x): return None\ndef rewrite(context): return []\n"})
        self.assertEqual(assess(runner,bad,suite)["audit"]["correct"],0)
