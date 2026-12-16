import unittest
from mindevolution.goals import Case
from mindevolution.program import Expr
from mindevolution.search import synthesize

class RepairV1(unittest.TestCase):
    def test_invalid_training_shapes(self):
        root=Expr("c",value=0)
        for cases in ((),(Case((1,),2),Case((2,3),4)),(Case((1,),2),Case((1,),3))):
            with self.subTest(cases=cases):
                with self.assertRaises(ValueError):
                    synthesize(cases,root,budget=32)

if __name__=="__main__": unittest.main()
