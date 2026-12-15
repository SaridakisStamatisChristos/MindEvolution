import unittest
from protocol import bank,manifest,score,canonical,majority
from analyze import validate

class ProtocolTests(unittest.TestCase):
    def test_paired_latent_inputs_and_disjoint_cases(self):
        m=manifest()
        rows=bank(101,m)
        self.assertEqual(len(rows),12)
        self.assertEqual(rows,bank(101,m))
        self.assertNotEqual(rows,bank(211,m))
        for r in rows:
            xs=[canonical(x) for split in r["cases"].values() for x,_ in split]
            self.assertEqual(len(xs),24)
            self.assertEqual(len(set(xs)),24)
        depths=[r for r in rows if r["axis"]=="depth"]
        self.assertTrue(all([y for _,y in r["cases"]["audit"]]==[y for _,y in depths[0]["cases"]["audit"]] for r in depths))
        widths=[r for r in rows if r["axis"]=="width"]
        self.assertTrue(all([x[:2] for x,_ in r["cases"]["train"]]==[x for x,_ in widths[0]["cases"]["train"]] for r in widths))
        comp=[r for r in rows if r["axis"]=="composition"]
        self.assertTrue(all([x for x,_ in r["cases"]["audit"]]==[x for x,_ in comp[0]["cases"]["audit"]] for r in comp))

    def test_typed_score(self):
        self.assertEqual(score([True,1,[2]],[1,1,[2]])["correct"],2)
        self.assertEqual(majority([[1,2],[2,2],[3,3]]),2)
        with self.assertRaises(ValueError): score([1],[])

    def test_missing_coverage(self):
        from protocol import digest
        m=manifest()
        with self.assertRaises(ValueError):
            validate({"experiment":m["experiment"],"manifest":digest(m),"commit":m["snapshot"],
                      "status":"executed","seed":101,"rows":[]},m)

if __name__=="__main__":
    unittest.main()
