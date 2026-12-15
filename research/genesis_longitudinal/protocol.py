"""Fixed-root trial evidence and saturation metrics."""
import hashlib
import json
from pathlib import Path

def manifest():
    return json.loads(Path(__file__).with_name("manifest.json").read_text())

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)

def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()

def source_digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def write_json(path,x):
    path=Path(path)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(path)

def metrics(rows):
    seen=set()
    qualified=set()
    statuses={}
    first={}
    for i,r in enumerate(rows):
        status=r["report"]["status"]
        statuses[status]=statuses.get(status,0)+1
        source=r["source"]
        if source is not None:
            seen.add(source)
            first.setdefault(source,i+1)
        if status=="qualified":
            qualified.add(source)
    return {"trials":len(rows),"distinct_sources":len(seen),"qualified_sources":len(qualified),
            "statuses":statuses,"last_new_source_trial":max(first.values(),default=0),
            "trial_calls":sum(r["report"]["calls"] for r in rows),
            "best_gain":max((r["report"].get("qualification",{}).get("gain",0) for r in rows if r["report"]["status"]=="qualified"),default=0)}
