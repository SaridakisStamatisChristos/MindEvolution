import unittest
from workloads import build,manifest,scope,canonical,measure,digest,control
class WorkloadTests(unittest.TestCase):
    def test_scopes_and_disjointness(self):
        m=manifest()
        for seed in m["seeds"]:
            rows=build(seed)
            self.assertEqual(len(rows),26)
            self.assertEqual(rows,build(seed))
            self.assertEqual(len({r["task"] for r in rows}),26)
            for r in rows:
                cases=r["cases"]
                xs=[canonical(x) for split in cases.values() for x,_ in split]
                self.assertEqual(len(xs),len(set(xs)))
                self.assertEqual(len(set(map(len,cases.values()))),1)
                self.assertEqual(r["workload"],digest({k:v for k,v in r.items() if k!="workload"}))
                for split in ("audit","shift"):
                    self.assertEqual(control(r,split,"majority")["total"],len(cases[split]))
            self.assertEqual([len(scope(seed,e,m)) for e in ("V8","flat","no_comp","V1","V3","V4")],[26,4,5,10,10,16])
        self.assertNotEqual(build(401),build(503))
    def test_typed_and_invalid(self):
        self.assertEqual(measure([[0,True],[1,1]],[{"observed":1},{"invalid":True}])["correct"],0)
        self.assertEqual(measure([[0,1]],[{"invalid":True}])["invalid"],1)
if __name__=="__main__": unittest.main()
