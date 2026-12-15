import tempfile
import unittest
from pathlib import Path
from pilot import load_manifest,identity,write_json
from analyze import summarize

class EvidenceTests(unittest.TestCase):
    def test_complete_zero_gain_is_not_failure(self):
        manifest=load_manifest()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for e in manifest["editions"]:
                for s in manifest["seeds"]:
                    folder=root/(e["id"]+"-"+str(s))
                    folder.mkdir()
                    write_json(folder/"report.json",{"edition":e["id"],"seed":s,"commit":e["sha"],
                        "manifest":identity(manifest),"experiment":manifest["experiment"],"status":"executed",
                        "seconds":1.0,"runtime_image":None,"records":[{"task":"fixed","workload":"same",
                        "before":{"correct":0,"total":4},"after":{"correct":0,"total":4}}]})
            result=summarize(root,manifest)
            self.assertTrue(result["execution_complete"])
            self.assertEqual(len(result["matched_integer_tasks"]),2)
            self.assertEqual(result["editions"]["V1"]["replicas"][0]["unchanged"],1)
            (root/"V7-17"/"report.json").unlink()
            self.assertFalse(summarize(root,manifest)["execution_complete"])

    def test_bad_identity_and_missing(self):
        manifest=load_manifest()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            write_json(root/"report.json",{"edition":"V1","seed":17,"commit":"wrong","manifest":identity(manifest)})
            result=summarize(root,manifest)
            self.assertFalse(result["execution_complete"])
            self.assertEqual(len(result["missing"]),14)
            self.assertTrue(result["errors"])

if __name__=="__main__":
    unittest.main()
