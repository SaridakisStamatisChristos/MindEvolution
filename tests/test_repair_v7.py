import unittest
from mindevolution.lab.controller import LabStore,Trial
from mindevolution.lab.bank import demo_bank
from mindevolution.pyrewrite.genome import Genome

class RepairV7(unittest.TestCase):
    def test_ledger_rejects_bad_provenance(self):
        g=Genome.from_data({"agent.py":"# fixture"})
        bank=demo_bank()
        with LabStore(":memory:") as s:
            parent=s.initialize_lab(bank,"fixture",g,{}, {})
            report={"bank":bank.identity,"runtime":"fixture","parent_source":g.digest,"status":"unchanged"}
            for group,data in (("unknown",report),(bank.groups[0][0],{**report,"runtime":"wrong"})):
                with self.assertRaises(ValueError): s.record(Trial(0,parent,0,group,17,g,data))
            self.assertEqual(s.trials(),[])

if __name__=="__main__": unittest.main()
