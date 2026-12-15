import unittest
from protocol import specification,reference,records,changes,scores,canonical,digest,manifest,put,get,compute
from analyze import validate

class ProtocolTests(unittest.TestCase):
    def test_tasks_distinguishable_and_splits_disjoint(self):
        for seed in manifest()["seeds"]:
            vectors=[]
            for task in manifest()["tasks"]:
                s=specification(seed,task)
                self.assertEqual(s,specification(seed,task))
                cases=[x for split in s["suite"].values() for x in split]
                keys=[canonical({"state":x.get("state"),"events":x["events"]}) for x in cases]
                self.assertEqual(len(keys),len(set(keys)))
                vectors.append(s["suite"]["train"][0]["expected"][-2:])
                y,state=reference(s["live_events"],{"persist":s["seed_value"]},task)
                self.assertEqual(y,s["live_expected"])
                self.assertEqual(state,s["final_records"])
            self.assertEqual(len({canonical(x) for x in vectors}),4)

    def test_type_sensitive_memory_and_overwrites(self):
        outputs,state=reference([put("k",1),put("k",True),get("k"),get("absent"),compute([1,-3])],{},"sum")
        self.assertEqual(canonical(outputs),canonical([True,True,True,None,-2]))
        self.assertEqual(canonical(state),canonical({"k":True}))
        self.assertEqual(scores([True,1],[1,1])["correct"],1)
        self.assertEqual(records({"items":{"a":1}}),{"a":1})
        self.assertEqual(records({"records":{"a":2},"version":2}),{"a":2})
        self.assertNotEqual(canonical(records({"records":{}})),canonical({"a":1}))

    def test_architecture_delta(self):
        self.assertEqual(changes({"agent.py":"a","old.py":"b"},{"agent.py":"c","new.py":"b"}),
                         {"changed":["agent.py"],"added":["new.py"],"removed":["old.py"]})

    def test_missing_coverage(self):
        m=manifest()
        e=m["editions"][0]
        with self.assertRaises(ValueError):
            validate({"edition":e["id"],"commit":e["sha"],"seed":101,"experiment":m["experiment"],
                      "manifest":digest(m),"status":"executed","rows":[]},m,None)

if __name__=="__main__":
    unittest.main()
