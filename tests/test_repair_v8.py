import unittest
from itertools import product
from mindevolution.v8 import synthesize,assess

class RepairV8(unittest.TestCase):
    def test_simple_threshold_prior_without_audit_feedback(self):
        def rows(points):
            return [[list(x),int((x[0]<0)!=(x[1]<0))] for x in points]
        tr=rows(product((-9,-5,4,8),repeat=2))
        ho=rows(product((-20,-12,11,19),repeat=2))
        audit=rows(product((-1,0,1),repeat=2))
        r=synthesize(tr,ho)
        self.assertEqual(assess(r.program,audit)["correct"],len(audit),r.data())

if __name__=="__main__": unittest.main()
