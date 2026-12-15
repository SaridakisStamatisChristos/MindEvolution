import json
import tempfile
import unittest
from pathlib import Path
from mindevolution.agent import Agent
from mindevolution.goals import Case, Goal, demo_goals, evaluate
from mindevolution.program import Expr, LIMIT, parse, replace
from mindevolution.search import synthesize
from mindevolution.store import Store

class ProgramTests(unittest.TestCase):
    def test_roundtrip_and_persistence(self):
        expr = Expr("add",(Expr("x",value=0),Expr("c",value=3)))
        self.assertEqual(parse(expr.canonical,1),expr)
        self.assertEqual(expr.run((9,)),12)
        self.assertEqual(replace(expr,(1,),Expr("c",value=4)).run((9,)),13)
        self.assertEqual(expr.run((9,)),12)

    def test_reject_invalid(self):
        for raw in ('["exec","ls"]','["x",1]','["c",true]','["c",1000000001]',
                    '["add",["c",1]]','["c",1,2]', '{}', '["x",-1]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse(raw,1)
        deep = '["abs",'*20+'["c",1]'+']'*20
        with self.assertRaises(ValueError):
            parse(deep,1)
        with self.assertRaises(ValueError):
            Expr("x",value=0).run((True,))

    def test_boolean_composition(self):
        goal = demo_goals()[-1]
        result = synthesize(goal.train,Expr("c",value=0),budget=5000)
        self.assertEqual(evaluate(result.program,goal.holdout).correct,len(goal.holdout))
        self.assertEqual(parse('["xor",["c",1],["c",0]]',1).run((0,)),1)

    def test_integer_semantics(self):
        for op,expected in (("add",LIMIT),("mul",LIMIT),("div",1),("mod",0)):
            expr = Expr(op,(Expr("c",value=LIMIT),Expr("c",value=LIMIT)))
            self.assertEqual(expr.run((0,)),expected)
        self.assertEqual(parse('["div",["c",5],["c",0]]',1).run((0,)),0)
        self.assertEqual(parse('["if",["c",0],["c",7],["c",9]]',1).run((0,)),9)

class GoalTests(unittest.TestCase):
    def test_leakage_and_signature(self):
        c = Case((1,),2)
        with self.assertRaises(ValueError):
            Goal("duplicate",(c,),(c,))
        with self.assertRaises(ValueError):
            Goal("width",(c,),(Case((1,2),3),))
        goal = demo_goals()[0]
        self.assertEqual(Goal.from_data(goal.data()),goal)
        self.assertEqual(goal.fingerprint,Goal.from_data(goal.data()).fingerprint)

    def test_search_determinism_and_accuracy(self):
        goal = demo_goals()[0]
        base = Expr("c",value=0)
        a = synthesize(goal.train,base,budget=5000,seed=9)
        b = synthesize(goal.train,base,budget=5000,seed=9)
        self.assertEqual(a,b)
        self.assertLessEqual(a.evaluations,5000)
        self.assertEqual(evaluate(a.program,goal.holdout).correct,len(goal.holdout))

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)/"mind.db"
        self.store = Store(self.path)
        self.goal = Goal("double",(Case((1,),2),Case((3,),6),Case((-2,),-4)),
                         (Case((4,),8),Case((9,),18),Case((-7,),-14)))
        self.store.register(self.goal)
        self.agent = Agent(self.store)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_evolve_execute_restart_rollback(self):
        baseline,_ = self.store.current("double")
        self.assertEqual(self.agent.act("double",(9,)),0)
        result = self.agent.evolve("double",budget=1500)
        self.assertTrue(result["accepted"])
        self.assertEqual(self.agent.act("double",(9,)),18)
        with Store(self.path) as recovered:
            self.assertEqual(Agent(recovered).act("double",(-11,)),-22)
            self.assertEqual(recovered.rollback("double"),baseline)
        self.assertEqual(self.agent.act("double",(9,)),0)
        self.assertEqual([x["kind"] for x in self.store.history("double")],
                         ["register","promote","rollback"])

    def test_no_regression_and_stale_parent(self):
        parent,_ = self.store.current("double")
        self.assertFalse(self.store.promote("double",parent,Expr("c",value=100),{}))
        candidate = parse('["add",["x",0],["x",0]]',1)
        self.assertTrue(self.store.promote("double",parent,candidate,{}))
        with self.assertRaises(RuntimeError):
            self.store.promote("double",parent,candidate,{})
        self.assertEqual(self.agent.act("double",(17,)),34)

    def test_holdout_blocks_training_only_solution(self):
        goal = Goal("trap",(Case((1,),1),),(Case((2,),0),))
        self.store.register(goal)
        parent,_ = self.store.current("trap")
        self.assertFalse(self.store.promote("trap",parent,Expr("x",value=0),{}))
        self.assertEqual(self.agent.act("trap",(2,)),0)

    def test_integrity_detection(self):
        rid,_ = self.store.current("double")
        self.store.db.execute("UPDATE revisions SET program=? WHERE id=?",('["c",2]',rid))
        with self.assertRaises(ValueError):
            self.store.current("double")

    def test_conflicting_registration(self):
        self.store.register(self.goal)
        with self.assertRaises(ValueError):
            self.store.register(Goal("double",(Case((1,),3),),(Case((2,),4),)))

    def test_pipeline(self):
        self.agent.evolve("double",budget=1500)
        self.assertEqual(self.agent.pipeline(("double","double"),(7,)),28)
        with self.assertRaises(ValueError):
            self.agent.pipeline((),(7,))

if __name__ == "__main__":
    unittest.main()
