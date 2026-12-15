import unittest
from protocol import metrics,digest,source_digest,manifest
from analyze import validate

class ProtocolTests(unittest.TestCase):
    def test_saturation(self):
        def row(source,status,calls,gain=0):
            return {"source":source,"report":{"status":status,"calls":calls,"qualification":{"gain":gain}}}
        rows=[row("a","qualified",20,7),row("b","qualified",20,7),
              row("a","duplicate",1),row("b","duplicate",1)]
        m=metrics(rows)
        self.assertEqual(m["trials"],4)
        self.assertEqual(m["distinct_sources"],2)
        self.assertEqual(m["qualified_sources"],2)
        self.assertEqual(m["last_new_source_trial"],2)
        self.assertEqual(m["statuses"]["duplicate"],2)
        self.assertEqual(m["trial_calls"],42)
        self.assertEqual(m["best_gain"],7)
    def test_empty_and_failed(self):
        self.assertEqual(metrics([])["last_new_source_trial"],0)
        self.assertEqual(metrics([{"source":None,"report":{"status":"failed","calls":1}}])["distinct_sources"],0)
    def test_missing_coverage(self):
        m=manifest()
        with self.assertRaises(ValueError):
            validate({"experiment":m["experiment"],"manifest":digest(m),"commit":m["snapshot"],
                      "status":"executed","rows":[],"batches":[],"baseline":{}},m,None)
    def test_source_digest(self):
        self.assertEqual(source_digest({"b.py":"b","agent.py":"a"}),source_digest({"agent.py":"a","b.py":"b"}))
        self.assertNotEqual(source_digest({"agent.py":"a"}),source_digest({"agent.py":"b"}))

if __name__=="__main__":
    unittest.main()
