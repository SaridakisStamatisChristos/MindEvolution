import unittest
from mindevolution.ecosystem.evaluation import Meter,BudgetExhausted

class Runner:
    def json_solve(self,g,inputs): return inputs

class RepairV4(unittest.TestCase):
    def test_budget_and_generator_inputs(self):
        for limit in (0,-1,True):
            with self.assertRaises(ValueError): Meter(Runner(),limit)
        m=Meter(Runner(),1)
        m.ceiling=100
        self.assertEqual(m.solve(None,iter([1,2])),(1,2))
        self.assertEqual(m.remaining,0)
        with self.assertRaises(BudgetExhausted): m.solve(None,[3])

if __name__=="__main__": unittest.main()
