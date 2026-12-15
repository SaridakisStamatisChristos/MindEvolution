import unittest
from protocol import bank,manifest,canonical,score,ref_path,ref_game,majority,digest
from analyze import validate,checked

class ProtocolTests(unittest.TestCase):
    def test_domain_bank_reproducibility_and_shift(self):
        m=manifest()
        rows=bank(101,m)
        self.assertEqual(len(rows),8)
        self.assertEqual(rows,bank(101,m))
        self.assertNotEqual(rows,bank(211,m))
        for r in rows:
            xs=[canonical(x) for split in r["cases"].values() for x,_ in split]
            self.assertEqual(len(xs),32)
            self.assertEqual(len(set(xs)),32)
            for x,_ in r["cases"]["shift"]:
                if r["domain"]=="array": self.assertTrue(10<=len(x)<=16)
                if r["domain"]=="text": self.assertTrue(set(x)<=set("XYZ012"))
                if r["domain"] in ("graph","game"): self.assertEqual(len(x["edges"]),16)
            for x,_ in r["cases"]["train"]:
                if r["domain"]=="array": self.assertTrue(3<=len(x)<=6)
                if r["domain"]=="text": self.assertTrue(set(x)<=set("abcdef"))
                if r["domain"] in ("graph","game"): self.assertEqual(len(x["edges"]),8)

    def test_reference_fixtures(self):
        g={"edges":[[1,2],[3],[3],[]],"start":0,"goal":3}
        self.assertEqual(ref_path(g),[0,1,3])
        self.assertEqual(ref_game(g),-1)
        g["start"]=1
        self.assertEqual(ref_game(g),3)
        g["start"]=3
        g["goal"]=0
        self.assertEqual(ref_path(g),[])

    def test_typed_score_and_failure_coverage(self):
        self.assertEqual(score([True,1,[2]],[1,1,[2]])["correct"],2)
        rows=[[0,1],[1,2]]
        checked({"correct":None,"total":2,"invalid":True},rows,True)
        with self.assertRaises(ValueError): checked({"correct":None,"total":2,"invalid":True},rows,False)
        with self.assertRaises(ValueError): checked({"correct":2,"total":2,"observed":[0,0]},rows,True)

    def test_missing_coverage(self):
        m=manifest()
        with self.assertRaises(ValueError):
            validate({"experiment":m["experiment"],"manifest":digest(m),"commit":m["snapshot"],
                      "status":"executed","seed":101,"rows":[]},m)

if __name__=="__main__":
    unittest.main()
