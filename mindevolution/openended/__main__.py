"""Run persistent open-ended evolution campaigns locally."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
from .campaign import Campaign,CampaignStore,Config
from ..pyrewrite import DockerRunner,Genome,RunError
from ..pyrewrite.genome import MAX_WIRE

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default="open-ended.sqlite3")
    p.add_argument("--image",default="python:3.13-slim")
    p.add_argument("--timeout",type=float,default=15)
    sub=p.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init")
    init.add_argument("--seed",type=int,default=17)
    init.add_argument("--population",type=int,default=3)
    init.add_argument("--budget",type=int,default=5000)
    init.add_argument("--proposals",type=int,default=2)
    init.add_argument("--meta-tasks",type=int,default=2)
    init.add_argument("--archive-capacity",type=int,default=24)
    init.add_argument("--bundle",type=Path)
    run=sub.add_parser("run")
    run.add_argument("--rounds",type=int,default=1)
    for name in ("status","history","rollback","export"):
        sub.add_parser(name)
    args=p.parse_args(argv)
    try:
        with CampaignStore(args.db) as store:
            if args.command=="history":
                result=store.history()
            elif args.command=="rollback":
                result={"checkpoint":store.rollback()}
            elif args.command=="export":
                active=store.current()
                if active is None:
                    raise ValueError("initialize campaign first")
                result=active[1].learner.data()
            else:
                campaign=Campaign(store,DockerRunner(image=args.image,timeout=args.timeout))
                if args.command=="init":
                    genome=None
                    if args.bundle:
                        with args.bundle.open("rb") as f:
                            raw=f.read(MAX_WIRE+1)
                        if len(raw)>MAX_WIRE:
                            raise ValueError("bundle too large")
                        genome=Genome.from_data(json.loads(raw))
                    result=campaign.initialize(seed=args.seed,genome=genome,
                        config=Config(args.population,args.budget,args.proposals,args.meta_tasks,args.archive_capacity))
                elif args.command=="run":
                    result=campaign.run(args.rounds)
                else:
                    result=campaign.status()
        print(json.dumps(result,indent=2))
    except (ValueError,KeyError,RunError,RuntimeError,OSError,sqlite3.Error,RecursionError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
