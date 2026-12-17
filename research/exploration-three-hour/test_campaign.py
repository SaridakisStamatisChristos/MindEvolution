"""Fast harness tests; no generated source is executed."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
import campaign
import summarize

class CandidateFailure(Exception):pass

class CampaignTest(unittest.TestCase):
    def test_exact_duration_and_editions(self):
        self.assertEqual(campaign.M["soft_seconds"],10800)
        self.assertEqual(set(campaign.M["snapshots"]),{"original",*(f"V{i}" for i in range(1,9))})
        self.assertNotIn("trial_caps",campaign.M)

    def test_recoverable_failure_is_logged_and_summary_keeps_running(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            calls=[]
            def run(seed,phase,dest):
                calls.append(seed)
                if len(calls)==1:raise CandidateFailure("bad candidate")
                return [{"task":"affine","after":{"correct":1,"total":1},"cold":{"correct":0,"total":1},"program":[1,2]}]
            ticks=iter(range(1000))
            with patch.object(campaign.time,"monotonic",side_effect=lambda:next(ticks)):
                r=campaign.run_loop("original",12,out,run,10,3,(CandidateFailure,))
            self.assertEqual(r["status"],"time_budget")
            self.assertEqual(r["errors"],1)
            self.assertGreater(r["completed"],0)
            self.assertGreaterEqual(r["seconds"],12)
            events=[json.loads(line) for line in (out/"observations.jsonl").read_text().splitlines()]
            self.assertEqual([x["seed"] for x in events],calls)
            (out/"identity.json").write_text(json.dumps({"edition":"original","commit":"test","seconds":12}))
            with patch.object(summarize,"M",{"snapshots":{"original":"test"},"soft_seconds":12,"seed_start":10,"seed_stride":3}):
                self.assertEqual(summarize.summarize(out),0)

    def test_unexpected_error_is_fatal(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            def run(*args):raise RuntimeError("configuration broken")
            with self.assertRaises(RuntimeError):
                campaign.run_loop("V1",10,out,run,1,1)
            self.assertEqual(json.loads((out/"report.json").read_text())["status"],"failed")

if __name__=="__main__":unittest.main()
