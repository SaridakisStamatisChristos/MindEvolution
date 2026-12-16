import unittest
from mindevolution.goals import Score
from mindevolution.pyrewrite.engine import Qualification

class RepairV2(unittest.TestCase):
    def test_incomplete_or_repartitioned_scores_cannot_qualify(self):
        old=Qualification(Score((5,5),10),Score((5,5),10))
        for candidate in (Qualification(Score((0,),1),Score((0,0),1)),
                          Qualification(Score((0,0,0),1),Score((0,),1))):
            self.assertFalse(candidate.improves(old))
        self.assertTrue(Qualification(Score((0,0),10),Score((0,0),10)).improves(old))

if __name__=="__main__": unittest.main()
