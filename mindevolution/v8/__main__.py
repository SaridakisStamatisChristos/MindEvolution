"""Run a fixed typed synthesis experiment from explicit JSON examples."""
import argparse
import json
from pathlib import Path
from .search import Config,synthesize,assess

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("examples",type=Path,help="JSON object containing train and holdout, optional audit")
    p.add_argument("--budget",type=int,default=5000)
    p.add_argument("--max-path",type=int,default=8)
    p.add_argument("--no-composition",action="store_true")
    args=p.parse_args()
    if args.examples.stat().st_size>1024*1024: p.error("examples file exceeds 1 MiB")
    data=json.loads(args.examples.read_text())
    if type(data) is not dict or set(data) not in ({"train","holdout"},{"train","holdout","audit"}):
        p.error("expected train, holdout and optional audit")
    from .search import rows_of
    from .expression import canonical
    if "audit" in data:
        audit=rows_of(data["audit"])
        known={canonical(x) for k in ("train","holdout") for x,_ in rows_of(data[k])}
        if known&{canonical(x) for x,_ in audit}: p.error("audit inputs overlap selection data")
    result=synthesize(data["train"],data["holdout"],Config(budget=args.budget,max_path=args.max_path,composition=not args.no_composition))
    report=result.data()
    if "audit" in data: report["audit"]=assess(result.program,audit)
    print(json.dumps(report,indent=2,sort_keys=True,allow_nan=False))

if __name__=="__main__":
    main()
