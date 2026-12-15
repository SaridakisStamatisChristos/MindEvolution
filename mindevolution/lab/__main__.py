"""Offline research laboratory. Experiments never activate proposed code."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from ..pyrewrite import DockerRunner,Genome,RunError
from ..pyrewrite.genome import MAX_WIRE
from ..programmable.world import ApprovedWorld
from ..wholeapp.bootstrap import seed_genome
from .bank import Bank,demo_bank,world_group
from .controller import Laboratory,LabStore

def read(path):
    with Path(path).open("rb") as f:
        data=f.read(MAX_WIRE+1)
    if len(data)>MAX_WIRE:
        raise ValueError("input file exceeds wire budget")
    return json.loads(data)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default="lab.sqlite3")
    p.add_argument("--image",default="python:3.13-slim")
    p.add_argument("--timeout",type=float,default=15)
    sub=p.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init")
    init.add_argument("--bank")
    init.add_argument("--bundle")
    run=sub.add_parser("run")
    run.add_argument("--rounds",type=int,default=4)
    run.add_argument("--seed",type=int,default=17)
    run.add_argument("--calls",type=int,default=512)
    for name in ("inspect","stage"):
        cmd=sub.add_parser(name)
        cmd.add_argument("trial",type=int)
    approve=sub.add_parser("approve")
    approve.add_argument("proposal",type=int)
    approve.add_argument("--source",required=True)
    act=sub.add_parser("act")
    act.add_argument("event")
    world=sub.add_parser("world-group")
    world.add_argument("world")
    world.add_argument("--seed",type=int,default=17)
    world.add_argument("--samples",type=int,default=4)
    world.add_argument("--operation",default="compute")
    world.add_argument("--field",default="values")
    for name in ("status","leaderboard","history","rollback","export"):
        sub.add_parser(name)
    args=p.parse_args(argv)
    try:
        if args.command=="world-group":
            runner=DockerRunner(image=args.image,timeout=args.timeout)
            result=world_group(runner,ApprovedWorld.from_data(read(args.world)),seed=args.seed,
                              samples=args.samples,operation=args.operation,field=args.field).data()
        else:
            with LabStore(args.db) as store:
                if args.command=="history":
                    result=[{"id":t.id,**t.data()} for t in store.trials()]
                elif args.command=="inspect":
                    t=store.trial(args.trial)
                    result={"id":t.id,**t.data(),"files":None if t.genome is None else t.genome.data()}
                elif args.command=="rollback":
                    result={"revision":store.rollback()}
                elif args.command=="export":
                    active=store.current()
                    if active is None:
                        raise ValueError("not initialized")
                    result={"source":active.genome.digest,"files":active.genome.data(),"state":active.state}
                else:
                    lab=Laboratory(store,DockerRunner(image=args.image,timeout=args.timeout))
                    if args.command=="init":
                        bank=Bank.from_data(read(args.bank)) if args.bank else demo_bank()
                        genome=Genome.from_data(read(args.bundle)) if args.bundle else seed_genome()
                        result=lab.initialize(bank,genome)
                    elif args.command=="run":
                        for row in lab.run(rounds=args.rounds,seed=args.seed,calls=args.calls):
                            print(json.dumps(row,sort_keys=True),flush=True)
                        return 0
                    elif args.command=="leaderboard": result=lab.leaderboard()
                    elif args.command=="stage": result=lab.stage(args.trial)
                    elif args.command=="approve": result=lab.application.approve(args.proposal,args.source)
                    elif args.command=="act": result=lab.application.act(json.loads(args.event))
                    else: result=lab.status()
        print(json.dumps(result,indent=2,ensure_ascii=True))
    except (ValueError,TypeError,KeyError,RunError,RuntimeError,OSError,sqlite3.Error,RecursionError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
