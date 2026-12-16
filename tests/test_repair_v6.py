import unittest
from mindevolution.wholeapp.contracts import Score,stable_episode
from mindevolution.pyrewrite.runner import RunError

class RepairV6(unittest.TestCase):
    def test_split_boundaries(self):
        self.assertFalse(Score((True,True),(True,),(True,)).no_regression(Score((True,),(True,True),(True,))))
    def test_request_isolation(self):
        class Mutator:
            def app_episode(self,g,request):
                x=request["state"]["x"]
                request["state"]["x"]+=1
                return {"state":{"x":x},"outputs":[]}
        q={"mode":"live","state":{"x":5},"events":[]}
        self.assertEqual(stable_episode(Mutator(),None,q)["state"],{"x":5})
        self.assertEqual(q["state"],{"x":5})
    def test_reused_response_cannot_hide_nondeterminism(self):
        class Mutator:
            def __init__(self): self.result={"state":{"x":0},"outputs":[]}
            def app_episode(self,g,request):
                self.result["state"]["x"]+=1
                return self.result
        with self.assertRaises(RunError):
            stable_episode(Mutator(),None,{"mode":"reset","events":[]})

if __name__=="__main__": unittest.main()
