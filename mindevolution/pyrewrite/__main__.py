"""CLI for the independent source-rewriting research backend."""
import argparse
import json
from pathlib import Path
import sys
import sqlite3
from .engine import PythonAgent,Registry
from .genome import Genome,MAX_WIRE
from .runner import DockerRunner,RunError
from ..goals import Goal,Case

def read_json(path):
    with Path(path).open("rb") as f:
        data = f.read(MAX_WIRE+1)
    if len(data)>MAX_WIRE:
        raise ValueError("JSON file exceeds limit")
    return json.loads(data)

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",default="python-mind.sqlite3")
    parser.add_argument("--image",default="python:3.13-slim")
    parser.add_argument("--timeout",type=float,default=15)
    commands = parser.add_subparsers(dest="command",required=True)
    for command in ("demo","cycle","evolve"):
        p = commands.add_parser(command)
        if command=="evolve":
            p.add_argument("goal")
        else:
            p.add_argument("--rounds",type=int,default=1)
        p.add_argument("--budget",type=int,default=5000)
        p.add_argument("--seed",type=int,default=17)
    for command in ("status","history","rollback","export","act","propose"):
        p = commands.add_parser(command)
        p.add_argument("goal")
        if command=="act":
            p.add_argument("inputs",nargs="+",type=int)
        elif command=="propose":
            p.add_argument("bundle")
    p = commands.add_parser("register")
    p.add_argument("goal_file")
    p.add_argument("--bundle")
    args = parser.parse_args(argv)
    try:
        with Registry(args.db) as registry:
            cmd = args.command
            if cmd=="history": result = registry.history(args.goal)
            elif cmd=="export": result = registry.snapshot(args.goal).genome.data()
            elif cmd=="rollback": result = {"revision":registry.rollback(args.goal)}
            else:
                agent = PythonAgent(registry,DockerRunner(image=args.image,timeout=args.timeout))
                if cmd=="register":
                    goal = Goal.from_data(read_json(args.goal_file))
                    genome = Genome.from_data(read_json(args.bundle)) if args.bundle else None
                    result = agent.register(goal,genome)
                elif cmd=="demo":
                    agent.register(Goal("double",(Case((1,),2),Case((-2,),-4),Case((5,),10)),
                                        (Case((7,),14),Case((-9,),-18),Case((0,),0))))
                    result = agent.cycle(rounds=args.rounds,search_budget=args.budget,seed=args.seed)
                elif cmd=="cycle":
                    result = agent.cycle(rounds=args.rounds,search_budget=args.budget,seed=args.seed)
                elif cmd=="evolve":
                    result = agent.evolve(args.goal,search_budget=args.budget,seed=args.seed)
                elif cmd=="status": result = agent.status(args.goal)
                elif cmd=="act": result = agent.act(args.goal,tuple(args.inputs))
                elif cmd=="propose": result = agent.propose(args.goal,Genome.from_data(read_json(args.bundle)))
            print(json.dumps(result,indent=2))
    except (ValueError,KeyError,RunError,RuntimeError,OSError,sqlite3.Error,RecursionError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
