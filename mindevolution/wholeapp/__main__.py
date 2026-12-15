"""Whole-application evolution laboratory: propose, inspect, approve, recover."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from ..pyrewrite import DockerRunner,Genome,RunError
from ..pyrewrite.genome import MAX_WIRE
from .bootstrap import seed_genome,demo_suite
from .contracts import Suite
from .controller import Application,Store

def read(path):
    with Path(path).open("rb") as f:
        raw=f.read(MAX_WIRE+1)
    if len(raw)>MAX_WIRE:
        raise ValueError("input file exceeds wire budget")
    return json.loads(raw)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default="wholeapp.sqlite3")
    p.add_argument("--image",default="python:3.13-slim")
    p.add_argument("--timeout",type=float,default=15)
    sub=p.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init")
    init.add_argument("--suite")
    init.add_argument("--bundle")
    act=sub.add_parser("act")
    act.add_argument("event",help="JSON event")
    inspect=sub.add_parser("inspect")
    inspect.add_argument("proposal",type=int)
    approve=sub.add_parser("approve")
    approve.add_argument("proposal",type=int)
    approve.add_argument("--source",required=True,help="Exact reviewed candidate SHA-256")
    for name in ("propose","status","history","rollback","export"):
        sub.add_parser(name)
    args=p.parse_args(argv)
    try:
        with Store(args.db) as store:
            if args.command=="history": result=store.history()
            elif args.command=="rollback": result={"revision":store.rollback()}
            elif args.command=="export":
                active=store.current()
                if active is None: raise ValueError("not initialized")
                result={"source":active.genome.digest,"files":active.genome.data(),"state":active.state}
            elif args.command=="inspect":
                parent,genome,report=store.pending(args.proposal)
                result={"parent":parent,"source":genome.digest,"files":genome.data(),"qualification":report}
            else:
                app=Application(store,DockerRunner(image=args.image,timeout=args.timeout))
                if args.command=="init":
                    suite=Suite.from_data(read(args.suite)) if args.suite else demo_suite()
                    genome=Genome.from_data(read(args.bundle)) if args.bundle else seed_genome()
                    result=app.initialize(suite,genome)
                elif args.command=="act": result=app.act(json.loads(args.event))
                elif args.command=="propose": result=app.propose()
                elif args.command=="approve": result=app.approve(args.proposal,args.source)
                else: result=app.status()
        print(json.dumps(result,indent=2,ensure_ascii=True))
    except (ValueError,TypeError,KeyError,RunError,RuntimeError,OSError,sqlite3.Error,RecursionError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
