"""Report actual default-learner behavior across all task families."""
import argparse
import json
import tempfile
from pathlib import Path

from mindevolution.openended.campaign import Campaign,CampaignStore,Config
from mindevolution.pyrewrite import DockerRunner

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--rounds",type=int,default=6)
    parser.add_argument("--output",type=Path,default=Path("openended-results.json"))
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp,CampaignStore(Path(tmp)/"campaign.db") as store:
        campaign=Campaign(store,DockerRunner(timeout=20))
        campaign.initialize(seed=17,config=Config(2,5000,2,1,12))
        records=[]
        for _ in range(args.rounds):
            report=campaign.step()
            records.append(report)
            print(json.dumps({"generation":report["generation"],"family":report["family"],
                              "external":report["external"],"world":report["world"],
                              "meta_accepted":bool(report["meta"] and report["meta"]["accepted"]),
                              "meta_gain":None if report["meta"] is None else
                              [report["meta"]["incumbent_gain"],report["meta"]["challenger_gain"]],
                              "population":len(report["selected"]),"transfers":len(report["transfer_candidates"]),
                              "proposals":len(report["ancestry"]),"fresh":report["fresh_learner_audit"]}),
                  flush=True)
        status=campaign.status()
        args.output.write_text(json.dumps({"records":records,"state":status},indent=2),encoding="utf-8")
        if status["generation"]!=args.rounds or not all(r["external_valid"] for r in records):
            raise SystemExit("campaign failed to complete valid external evaluations")

if __name__=="__main__":
    main()
