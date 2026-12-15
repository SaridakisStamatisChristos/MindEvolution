"""Local command line interface; all state stays in an explicit database."""
import argparse
import json
from pathlib import Path
import sys
from .agent import Agent
from .goals import Goal, demo_goals
from .store import Store

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="mind.sqlite3")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("demo","cycle","evolve"):
        p = sub.add_parser(command)
        if command == "evolve":
            p.add_argument("goal")
        else:
            p.add_argument("--rounds",type=int,default=1)
        p.add_argument("--budget",type=int,default=5000)
        p.add_argument("--seed",type=int,default=17)
    for command in ("status","history","rollback","act"):
        p = sub.add_parser(command)
        p.add_argument("goal")
        if command == "act":
            p.add_argument("inputs",nargs="+",type=int)
    p = sub.add_parser("world-demo")
    p.add_argument("--budget",type=int,default=5000)
    p.add_argument("--seed",type=int,default=17)
    p = sub.add_parser("register")
    p.add_argument("file",type=Path)
    p = sub.add_parser("pipeline")
    p.add_argument("stages",help="comma-separated capability names")
    p.add_argument("inputs",nargs="+",type=int)
    args = parser.parse_args(argv)
    try:
        with Store(args.db) as store:
            agent = Agent(store)
            cmd = args.command
            if cmd == "register":
                with args.file.open("rb") as f:
                    data = f.read(262145)
                if len(data)>262144:
                    raise ValueError("goal file exceeds 256 KiB")
                goal = Goal.from_data(json.loads(data))
                store.register(goal)
                output = agent.reflect(goal.name)
            elif cmd == "world-demo":
                from .world import line_world, learn_world
                output = learn_world(store,line_world(),name="navigation",budget=args.budget,seed=args.seed)
            elif cmd in ("demo","cycle"):
                if cmd == "demo":
                    for goal in demo_goals():
                        store.register(goal)
                output = agent.cycle(budget=args.budget,seed=args.seed,rounds=args.rounds)
            elif cmd == "evolve":
                output = agent.evolve(args.goal,budget=args.budget,seed=args.seed)
            elif cmd == "status": output = agent.reflect(args.goal)
            elif cmd == "history": output = store.history(args.goal)
            elif cmd == "rollback": output = {"revision":store.rollback(args.goal)}
            elif cmd == "act": output = agent.act(args.goal,tuple(args.inputs))
            elif cmd == "pipeline": output = agent.pipeline(tuple(args.stages.split(",")),tuple(args.inputs))
            print(json.dumps(output,indent=2))
    except (ValueError,KeyError,OSError,RuntimeError,RecursionError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    return 0
