import unittest
from fractions import Fraction
from mindevolution.pyrewrite.genome import Genome
from mindevolution.openended.population import Evaluation,novelty

class RepairV3(unittest.TestCase):
    def test_split_lengths_checked_separately(self):
        g=Genome.from_data({"agent.py":"# fixture"})
        old=Evaluation(g,(0,0),(0,0),(1,1),(1,1))
        short=Evaluation(g,(0,),(0,0),(0,),(0,0))
        shifted=Evaluation(g,(0,0,0),(0,),(0,0,0),(0,))
        self.assertFalse(short.no_regression(old))
        self.assertFalse(shifted.no_regression(old))
    def test_generator_archive(self):
        self.assertEqual(novelty((1,2),iter([(1,2),(1,3)])),Fraction(1,4))

if __name__=="__main__": unittest.main()
