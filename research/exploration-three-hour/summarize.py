"""Stream evidence, verify full-duration completion, compare paired task scores."""
from collections import defaultdict, Counter
import hashlib,json,sys
from pathlib import Path
M=json.loads(Path(__file__).with_name("manifest.json").read_text())
def key(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def pct(a,b):return f"{100*a/b:.3f}%" if b else "n/a"
def add(stats,row,field):
    v=row.get(field)
    if isinstance(v,dict) and "correct" in v and "total" in v:
        c,n=v["correct"],v["total"]
        if not (type(c) is int and type(n) is int and 0<=c<=n):
            raise ValueError("invalid score")
        stats[field+"_correct"]+=c;stats[field+"_total"]+=n
        stats[field+"_invalid"]+=v.get("invalid",0)
def table(stats,field):
    c,n=stats[field+"_correct"],stats[field+"_total"]
    return f"{c}/{n} ({pct(c,n)})" if n else "n/a"
def summarize(root):
    errors=[];seen=set();details=[]
    print("# Three-hour learning and isolated candidate evaluation\n")
    print("| Edition | Minutes | Completed/attempts | Failed trials | Audit | Paired cold audit | Shift | Distinct observed | Invalid cases |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for p in sorted(Path(root).rglob("identity.json")):
        d=json.loads(p.read_text());e=d["edition"]
        if e not in M["snapshots"] or e in seen or d["commit"]!=M["snapshots"][e] or d["seconds"]!=M["soft_seconds"]:
            errors.append("identity mismatch "+e);continue
        seen.add(e)
        if not (p.parent/"report.json").is_file() or not (p.parent/"observations.jsonl").is_file():
            errors.append("missing evidence "+e);continue
        report=json.loads((p.parent/"report.json").read_text())
        stats=Counter();hyp=set();phases=defaultdict(Counter);tasks=defaultdict(Counter)
        attempts=completed=failed=0
        with (p.parent/"observations.jsonl").open(encoding="utf-8") as log:
            for line in log:
                r=json.loads(line)
                if r["seed"]!=M["seed_start"]+attempts*M["seed_stride"]:
                    errors.append("seed mismatch "+e)
                attempts+=1
                if "error" in r: failed+=1;continue
                completed+=1
                for row in r["rows"]:
                    counts=(stats,phases[r["phase"]],tasks[row["task"]])
                    for s in counts:
                        for field in ("before","after","cold","shift","cold_shift"):
                            add(s,row,field)
                        s["rows"]+=1
                        s["reused"]+=int(row.get("reused",False))
                        s["candidate_failures"]+=sum(c.get("status") in ("invalid","rewrite_failed","audit_failed") for c in row.get("candidates",[]))
                        s["invalid_rows"]+=int(not row.get("after") or row.get("trial",{}).get("valid") is False)
                    if e in ("original","V1","V8"):hyp.add(key(row["program"]))
                    elif e=="V2":hyp.update(c["source"] for c in row.get("candidates",[]) if "source" in c)
                    elif e=="V4" and row.get("generated"):hyp.add(key(row["world"]))
                    elif e=="V6" and (p.parent/str(r["seed"])/"proposal.json").exists():
                        hyp.add(key(json.loads((p.parent/str(r["seed"])/"proposal.json").read_text()).get("files",{})))
                    elif e=="V7" and row.get("trial",{}).get("source"):hyp.add(row["trial"]["source"])
        if report["status"]!="time_budget" or report["seconds"]<M["soft_seconds"] or not completed or (attempts,completed,failed)!=(report["attempts"],report["completed"],report["errors"]):
            errors.append("incomplete "+e)
        distinct=len(hyp) if e not in ("V3","V5") else "not measured"
        print(f"| {e} | {report['seconds']/60:.2f} | {completed}/{attempts} | {failed} | {table(stats,'after')} | {table(stats,'cold')} | {table(stats,'shift')} | {distinct} | {stats['after_invalid']+stats['shift_invalid']} |")
        details.append((e,phases,tasks,stats))
    for e,phases,tasks,stats in details:
        print(f"\n## {e} — phases and task breakdown\n")
        print(f"Invalid rows: {stats['invalid_rows']}; candidate failures: {stats['candidate_failures']}; explicit prior-program selections: {stats['reused']}.")
        print("\n| Phase/task | Rows | Initial | Audit | Paired cold | Shift | Cold shift |")
        print("|---|---:|---:|---:|---:|---:|---:|")
        for label,s in [(f"Hour {k+1}",s) for k,s in sorted(phases.items())]+list(sorted(tasks.items())):
            label=str(label).replace("|","/")
            print(f"| {label} | {s['rows']} | {table(s,'before')} | {table(s,'after')} | {table(s,'cold')} | {table(s,'shift')} | {table(s,'cold_shift')} |")
    missing=sorted(set(M["snapshots"])-seen)
    print("\nOriginal and V1 compare equal per-arm training budgets; V8 compares fresh synthesis to selection with a prior-program library. Audit data does not select programs. V2–V7 evaluate fixed-root candidates; V5 uses a supplied solver and V6/V7 predefined proposals. Distinct encodings are not semantic novelty, and accuracy is descriptive across different workloads. This is not a recursive executable self-modification experiment.")
    print(f"\nMissing: {missing}; errors: {errors}.")
    return int(bool(missing or errors))
if __name__=="__main__":sys.exit(summarize(sys.argv[1]))
