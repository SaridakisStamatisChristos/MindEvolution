import tempfile
import unittest
from pathlib import Path
from workloads import manifest,digest,make_workloads,measure,control,write_json
from analyze import summarize,checked_score

class ProtocolTests(unittest.TestCase):
    def test_workloads_are_reproducible_disjoint_and_shifted(self):
        for seed in manifest()["seeds"]:
            bank=make_workloads(seed)
            self.assertEqual(bank,make_workloads(seed))
            self.assertEqual(sorted(bank),manifest()["tasks"])
            for data in bank.values():
                xs=[tuple(x) for split in data.values() for x,_ in split]
                self.assertEqual(len(xs),64)
                self.assertEqual(len(set(xs)),64)
                self.assertTrue(all(abs(v)<=40 for s in ("train","holdout","audit") for x,_ in data[s] for v in x))
                self.assertTrue(all(101<=abs(v)<=300 for x,_ in data["shift"] for v in x))
                self.assertTrue(all(abs(y)<=1000000000 for s in data.values() for _,y in s))
        self.assertNotEqual(make_workloads(101),make_workloads(211))

    def test_invalid_is_not_success_and_counterexamples_checked(self):
        rows=[[[1],2],[[3],4]]
        self.assertEqual(checked_score(measure(rows,[0,4]),rows,invalid_ok=True)["correct"],1)
        self.assertEqual(checked_score({"correct":None,"total":2,"invalid":True},rows,invalid_ok=True)["valid"],0)
        broken=measure(rows,[0,4])
        broken["mismatches"][0]["expected"]=5
        with self.assertRaises(ValueError):
            checked_score(broken,rows,invalid_ok=True)

    def test_aggregate_requires_full_identity_and_coverage(self):
        m=manifest()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for e in m["editions"]:
                for seed in m["seeds"]:
                    p=root/(e["id"]+"-"+str(seed))
                    p.mkdir()
                    bank=make_workloads(seed)
                    write_json(p/"workloads.json",bank)
                    rows=[]
                    for task,data in bank.items():
                        scores={s:measure(data[s],[0]*len(data[s])) for s in ("audit","shift")}
                        rows.append({"task":task,"workload":digest(data),"baseline":scores,"selected":scores,
                                     "control":control(data),"calls":0,"seconds":0.0,"accepted":False,"source":"fixture"})
                    write_json(p/"report.json",{"edition":e["id"],"seed":seed,"commit":e["sha"],"manifest":digest(m),
                        "experiment":m["experiment"],"status":"executed","rows":rows,"seconds":1.0,"runtime_image":None})
            result=summarize(root,m)
            self.assertTrue(result["execution_complete"])
            self.assertEqual(len(result["paired"]),18)
            (root/"V3-307"/"workloads.json").unlink()
            self.assertFalse(summarize(root,m)["execution_complete"])

if __name__=="__main__":
    unittest.main()
