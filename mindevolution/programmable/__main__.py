"""Assess a manually selected source genome against an approved Python world."""
import argparse
import json
from pathlib import Path
import sys
from .world import ApprovedWorld,build_suite,assess
from ..pyrewrite import DockerRunner,Genome,RunError
from ..pyrewrite.genome import MAX_WIRE

def read(path):
    with Path(path).open("rb") as f:
        data=f.read(MAX_WIRE+1)
    if len(data)>MAX_WIRE:
        raise ValueError("input file exceeds wire budget")
    return json.loads(data)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("world",help="operator-approved reference bundle and fixtures JSON")
    p.add_argument("candidate",help="solver genome JSON")
    p.add_argument("--seed",type=int,default=17)
    p.add_argument("--samples",type=int,default=16)
    p.add_argument("--image",default="python:3.13-slim")
    p.add_argument("--timeout",type=float,default=15)
    a=p.parse_args(argv)
    try:
        runner=DockerRunner(image=a.image,timeout=a.timeout)
        world=ApprovedWorld.from_data(read(a.world))
        candidate=Genome.from_data(read(a.candidate))
        suite=build_suite(runner,world,seed=a.seed,count=a.samples)
        print(json.dumps(assess(runner,candidate,suite),indent=2))
    except (ValueError,TypeError,KeyError,RunError,OSError,RecursionError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
