"""Reconcile teacher provenance, case evidence and separate scientific outcomes."""
import argparse
import json
from pathlib import Path
from protocol import manifest,canonical,digest,write_json,complexity,reward,score,majority

def validate(r,m):
    if r["experiment"]!=m["experiment"] or r["manifest"]!=digest(m) or r["commit"]!=m["snapshot"] or r["status"]!="executed":
        raise ValueError("report provenance or execution mismatch")
    teachers=r["teachers"]
    if [t["mode"] for t in teachers]!=m["modes"]:
        raise ValueError("teacher coverage mismatch")
    if any(t["status"] not in ("ok","failed") or len(t["proposed"])>m["worlds_per_teacher"] or t["calls"]!=1 for t in teachers):
        raise ValueError("invalid teacher evidence")
    rows=r["worlds"]
    by_id={w["world_id"]:w for w in rows}
    initial={w["world_id"] for w in rows if "initial" in w["origins"]}
    proposed={wid for t in teachers for wid in t["proposed"]}
    if len(by_id)!=len(rows) or len(initial)!=m["initial_world_count"] or set(by_id)!=initial|proposed:
        raise ValueError("world coverage mismatch")
    for wid,w in by_id.items():
        origins=(["initial"] if wid in initial else [])+[t["mode"] for t in teachers if wid in t["proposed"]]
        if sorted(origins)!=w["origins"] or w["category"]!=("initial" if wid in initial else "generated"):
            raise ValueError("origin mismatch")
        if digest(w["world"])!=wid or complexity(w["world"])!=w["complexity"]:
            raise ValueError("world identity mismatch")
        if type(w["calls"]) is not int or not 0<=w["calls"]<=m["calls_per_world"]:
            raise ValueError("call budget exceeded")
        if w["status"] not in ("invalid_world","invalid_solver","evaluated"):
            raise ValueError("invalid status")
        if w["status"]=="invalid_world":
            continue
        cases=w["cases"]
        n=m["samples_per_split"]
        if set(cases)!={"train","holdout","audit"} or any(len(c)!=n for c in cases.values()) or digest(cases)!=w["workload"]:
            raise ValueError("case identity or count mismatch")
        inputs=[canonical(x) for group in cases.values() for x,_ in group]
        if len(set(inputs))!=len(inputs):
            raise ValueError("split overlap")
        if w["status"]!="evaluated":
            continue
        expected=[y for _,y in cases["audit"]]
        for mode in ("before","after","control"):
            s=w[mode]
            actual=list(expected)
            seen=set()
            for item in s["mismatches"]:
                i=item["index"]
                if type(i) is not int or not 0<=i<n or i in seen or canonical(item["expected"])!=canonical(expected[i]):
                    raise ValueError("bad counterexample")
                seen.add(i)
                actual[i]=item["observed"]
            if score(expected,actual)!=s:
                raise ValueError("score mismatch")
        if w["control"]!=score(expected,[majority(cases["train"])]*n) or w["root"]!=r["root"]:
            raise ValueError("control or root mismatch")
        if any(type(w[k]) is not int or not 0<=w[k]<=n for k in ("parent_holdout","selected_holdout")):
            raise ValueError("holdout count mismatch")
        if w["gain"]!=w["after"]["correct"]-w["before"]["correct"] or w["credit"]!=reward(w["parent_holdout"],w["selected_holdout"],w["after"]["correct"],True,n):
            raise ValueError("gain or credit mismatch")
    return rows

def metrics(rows,n):
    valid=[w for w in rows if w["status"]=="evaluated"]
    return {"worlds":len(rows),"valid":len(valid),"invalid":len(rows)-len(valid),
            "before":sum(w["before"]["correct"] for w in valid),
            "after":sum(w["after"]["correct"] for w in valid),
            "control":sum(w["control"]["correct"] for w in valid),
            "total":n*len(valid),"attempted_total":n*len(rows),
            "positive":sum(w["gain"]>0 for w in valid),"flat":sum(w["gain"]==0 for w in valid),
            "negative":sum(w["gain"]<0 for w in valid),"mastered":sum(w["after"]["correct"]==n for w in valid),
            "credit_without_audit_gain":sum(w["credit"]>0 and w["gain"]<=0 for w in valid),
            "rewrite_failures":sum("rewrite_error" in w for w in rows),"calls":sum(w["calls"] for w in rows)}

def summarize(root,m):
    reports={}
    errors=[]
    for path in sorted(root.rglob("report.json")):
        try:
            r=json.loads(path.read_text())
            seed=r["seed"]
            if seed not in m["seeds"] or seed in reports:
                raise ValueError("unexpected or duplicate seed")
            validate(r,m)
            reports[seed]=r
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(str(path)+": "+str(exc))
    rows=[w for r in reports.values() for w in r["worlds"]]
    n=m["samples_per_split"]
    summary={k:metrics([w for w in rows if w["category"]==k],n) for k in ("initial","generated")}
    modes={}
    for mode in m["modes"]:
        ts=[t for r in reports.values() for t in r["teachers"] if t["mode"]==mode]
        modes[mode]={"teacher_calls":sum(t["calls"] for t in ts),"failed_calls":sum(t["status"]=="failed" for t in ts),
                     "proposals":sum(len(t["proposed"]) for t in ts),"rejected":sum(t["rejected"] for t in ts),
                     "source_descendants":sum(len(t["offspring"]) for t in ts),
                     **metrics([w for w in rows if mode in w["origins"] and w["category"]=="generated"],n)}
    missing=sorted(set(m["seeds"])-set(reports))
    return {"experiment":m["experiment"],"complete":not(missing or errors),"missing":missing,"errors":errors,
            "replicas":len(reports),"categories":summary,"modes":modes,
            "per_seed":{str(k):{c:metrics([w for w in r["worlds"] if w["category"]==c],n) for c in summary} for k,r in reports.items()},
            "interpretation":"Different worlds have different intrinsic difficulty; this is descriptive, not a causal test of teacher advantage. Duplicate worlds are evaluated once per seed and may appear in multiple mode summaries. No descendants execute as proposal parents. No sustained co-evolution claim."}

def markdown(s):
    lines=["# Genesis E: teacher-generated challenge observations","",
           f"Replicas: {s['replicas']}; complete: {s['complete']}.","",
           "| Group | Valid/worlds | Before | After | Majority control | Gain +/0/- | Mastered | Credit without gain |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k,v in {**s["categories"],**s["modes"]}.items():
        lines.append(f"| {k} | {v['valid']}/{v['worlds']} | {v['before']}/{v['total']} | {v['after']}/{v['total']} | {v['control']}/{v['total']} | {v['positive']}/{v['flat']}/{v['negative']} | {v['mastered']} | {v['credit_without_audit_gain']} |")
    lines+=["","## Teacher source proposals","","| Mode | World proposals | Rejected | Source descendants | Failed calls |","|---|---:|---:|---:|---:|"]
    for k,v in s["modes"].items():
        lines.append(f"| {k} | {v['proposals']} | {v['rejected']} | {v['source_descendants']} | {v['failed_calls']} |")
    lines+=["",s["interpretation"],"",f"Missing: {s['missing']}; errors: {s['errors']}."]
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    s=summarize(a.input,manifest())
    write_json(a.output/"summary.json",s)
    md=markdown(s)
    (a.output/"summary.md").write_text(md)
    print(md)
    return 0 if s["complete"] else 1

if __name__=="__main__":
    raise SystemExit(main())
