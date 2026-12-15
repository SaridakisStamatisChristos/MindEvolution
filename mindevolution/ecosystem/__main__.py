"""Local co-evolution laboratory CLI."""
import argparse
import json
import sqlite3
import sys
from .campaign import Config,Ecosystem,Store
from ..pyrewrite import DockerRunner,RunError

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default="ecosystem.sqlite3")
    p.add_argument("--image",default="python:3.13-slim")
    p.add_argument("--timeout",type=float,default=15)
    sub=p.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init")
    init.add_argument("--seed",type=int,default=17)
    init.add_argument("--calls",type=int,default=120)
    init.add_argument("--samples",type=int,default=8)
    init.add_argument("--search",type=int,default=4000)
    init.add_argument("--memory",type=int,default=48)
    init.add_argument("--population",type=int,default=2)
    init.add_argument("--proposals",type=int,default=2)
    run=sub.add_parser("run")
    run.add_argument("--rounds",type=int,default=1)
    for name in ("status","history","rollback","export"):
        sub.add_parser(name)
    args=p.parse_args(argv)
    try:
        with Store(args.db) as store:
            if args.command=="history": result=store.history()
            elif args.command=="rollback": result={"checkpoint":store.rollback()}
            elif args.command=="export":
                current=store.current()
                if current is None: raise ValueError("initialize ecosystem first")
                result=current[1].data()
            else:
                engine=Ecosystem(store,DockerRunner(image=args.image,timeout=args.timeout))
                if args.command=="init":
                    result=engine.initialize(seed=args.seed,config=Config(args.calls,args.samples,args.search,
                                                                         args.memory,args.population,args.proposals))
                elif args.command=="run":
                    if args.rounds<1: raise ValueError("positive generation count required")
                    # Stream completed checkpoints; avoid holding an unlimited campaign in memory.
                    for _ in range(args.rounds):
                        print(json.dumps(engine.step(),sort_keys=True),flush=True)
                    return 0
                else: result=engine.status()
        print(json.dumps(result,indent=2))
    except (ValueError,TypeError,KeyError,RunError,RuntimeError,OSError,sqlite3.Error,RecursionError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
