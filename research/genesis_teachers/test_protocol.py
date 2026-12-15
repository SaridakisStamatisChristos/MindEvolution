import unittest
from protocol import score,majority,complexity,reward,digest,manifest
from analyze import validate,metrics

class ProtocolTests(unittest.TestCase):
    def test_exact_json_and_control(self):
        self.assertEqual(score([True,1,[2]],[1,1,[2]])["correct"],2)
        self.assertEqual(majority([(0,2),(1,3),(2,2)]),2)

    def test_credit_can_disagree_with_external_gain(self):
        self.assertEqual(reward(0,4,0,True,8),4)
        self.assertEqual(reward(0,4,8,True,8),5)
        self.assertEqual(reward(0,4,8,False,8),0)

    def test_structural_metrics(self):
        w={"schema":["int",0,10],"rule":["input"]}
        self.assertEqual(complexity(w),{"schema_nodes":4,"schema_depth":2,"rule_nodes":2,"rule_depth":2})
        self.assertEqual(digest(w),digest(dict(reversed(list(w.items())))))

    def test_invalid_worlds_not_counted_as_mastered(self):
        self.assertEqual(metrics([{"status":"invalid_world","calls":0}],8)["attempted_total"],8)
        self.assertEqual(metrics([{"status":"invalid_world","calls":0}],8)["mastered"],0)

    def test_missing_world_rejected(self):
        m=manifest()
        report={"experiment":m["experiment"],"manifest":digest(m),"commit":m["snapshot"],
                "status":"executed","teachers":[{"mode":k,"status":"ok","proposed":[],"calls":1} for k in m["modes"]],
                "worlds":[]}
        with self.assertRaises(ValueError):
            validate(report,m)

if __name__=="__main__":
    unittest.main()
