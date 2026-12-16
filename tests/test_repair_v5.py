import unittest
from mindevolution.programmable.world import EvaluationSuite

class RepairV5(unittest.TestCase):
    def test_no_split_leakage_or_malformed_rows(self):
        a,b,c=(("1","2"),),(("3","4"),),(("5","6"),)
        self.assertIsInstance(EvaluationSuite("world","runtime",a,b,c).identity,str)
        for splits in ((a,a,c),(a,b,()),(a,b,((" 5","6"),)),(list(a),b,c)):
            with self.subTest(splits=splits):
                with self.assertRaises(ValueError): EvaluationSuite("world","runtime",*splits)

if __name__=="__main__": unittest.main()
