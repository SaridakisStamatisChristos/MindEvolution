"""Check paired evidence and evaluate preregistered performance gates."""
import argparse
import json
from pathlib import Path
from workloads import manifest,scope,digest,write_json,measure,control,canonical

SPLITS=("audit","shift")

def require(ok,message):
    if not ok: raise ValueError(message)

def validate(r,m,candidate,folder):
    e=r["engine"]
    require(e in m["engines"] and r["seed"] in m["seeds"],"unexpected replica")
    require(r["experiment"]==m["experiment"] and r["manifest"]==digest(m) and r["candidate_sha"]==candidate
            and r["commit"]==m["engines"][e].get("sha",candidate) and r["status"]=="executed",
            "source/protocol/execution mismatch")
    specs=scope(r["seed"],e,m)
    require(json.loads((folder/"workloads.json").read_text())==specs,"workload archive mismatch")
    expected={s["task"]:s for s in specs}
    found={}
    for row in r["rows"]:
        key=row["task"]
        require(key in expected and key not in found,"unexpected/duplicate task")
        spec=expected[key]
        require(all(row[k]==spec[k] for k in ("group","workload","preserved")),"task identity mismatch")
        require(type(row["calls"]) is int and row["calls"]>=0,"invalid execution accounting")
        kinds=["majority","zero"]+(["nearest"] if spec["group"]=="arithmetic" else [])
        require(row["controls"]=={k:{s:control(spec,s,k) for s in SPLITS} for k in kinds},"control mismatch")
        for split in SPLITS:
            s=row["selected"][split]
            require(measure(spec["cases"][split],s["observations"])==s,"score mismatch")
        if e in ("V8","flat","no_comp"):
            from mindevolution.v8 import Expr,assess
            d=row["details"]
            program=Expr.from_data(d["program"])
            require(program.digest==d["source"] and program.size==d["nodes"],"expression identity mismatch")
            require(type(d["evaluations"]) is int and 1<=d["evaluations"]<=m["budget"],"search budget mismatch")
            require(0<=d["behavioral_signatures"]<=d["evaluations"],"signature accounting mismatch")
            for split in ("train","holdout"):
                require(assess(program,spec["cases"][split])==d[split],"selection evidence mismatch")
            for split in SPLITS:
                require(assess(program,spec["cases"][split])==row["selected"][split],"independent expression replay mismatch")
        found[key]=row
    require(set(found)==set(expected),"missing task")
    return found

def summarize(root,m,candidate):
    reports={}
    errors=[]
    for p in sorted(root.rglob("report.json")):
        try:
            r=json.loads(p.read_text())
            key=(r["engine"],r["seed"])
            require(key not in reports,"duplicate replica")
            reports[key]=validate(r,m,candidate,p.parent)
        except (ValueError,TypeError,KeyError,OSError) as exc:
            errors.append(str(p)+": "+str(exc))
    missing=sorted({(e,s) for e in m["engines"] for s in m["seeds"]}-set(reports))
    records=[]
    for engine,cfg in m["engines"].items():
        for group in cfg["scope"]:
            rows=[row for (e,s),r in reports.items() if e==engine for row in r.values() if row["group"]==group]
            if not rows: continue
            result={"engine":engine,"group":group,"trials":len(rows),"calls":sum(r["calls"] for r in rows),
                    "seconds":round(sum(r["seconds"] for r in rows),6)}
            for split in SPLITS:
                result[split]={k:sum(r["selected"][split][k] for r in rows) for k in ("correct","total","invalid")}
            records.append(result)
    complete=not(missing or errors)
    gates=[]
    task_rows=[]
    if complete:
        for group,target in m["targets"].items():
            for split in SPLITS:
                a=next(r for r in records if r["engine"]=="V8" and r["group"]==group)[split]
                baseline=next(r for r in records if r["engine"]=="V4" and r["group"]==group)[split]
                gates.append({"name":group+"-"+split,"passed":a["correct"]/a["total"]>=target and a["correct"]>baseline["correct"],
                              "correct":a["correct"],"total":a["total"],"baseline_correct":baseline["correct"],"target":target})
        for name,row0 in reports[("V8",m["seeds"][0])].items():
            group=row0["group"]
            row={"task":name,"group":group}
            for engine in m["engines"]:
                if group not in m["engines"][engine]["scope"]: continue
                group_rows=[reports[(engine,s)][name] for s in m["seeds"]]
                row[engine]={k:{metric:sum(r["selected"][k][metric] for r in group_rows)
                                for metric in ("correct","total","invalid")} for k in SPLITS}
            controls=["majority","zero"]+(["nearest"] if group=="arithmetic" else [])
            for control_name in controls:
                row[control_name]={k:{metric:sum(reports[("V8",s)][name]["controls"][control_name][k][metric] for s in m["seeds"])
                                       for metric in ("correct","total","invalid")} for k in SPLITS}
            task_rows.append(row)
            if row0["preserved"]:
                competitors=["V1","V3"] if group=="arithmetic" else ["V4"]
                for split in SPLITS:
                    best=max(row[e][split]["correct"] for e in competitors)
                    observed=row["V8"][split]
                    gates.append({"name":"preserve-"+name+"-"+split,"passed":observed["correct"]>=best,
                                  "correct":observed["correct"],"total":observed["total"],"baseline_correct":best})
    return {"experiment":m["experiment"],"candidate_sha":candidate,"complete":complete,"received":len(reports),
            "missing":missing,"errors":errors,"groups":records,"tasks":task_rows,"gates":gates,
            "performance_pass":complete and bool(gates) and all(g["passed"] for g in gates),
            "interpretation":"Different engine budgets measure different operations. All results are finite descriptive comparisons, not general correctness or SOTA. Graph primitives are supplied. Failed gates are retained."}

def markdown(s):
    lines=["# V8 qualification",f"Reports: {s['received']}; complete: {s['complete']}; performance pass: {s['performance_pass']}.","",
           "| Engine | Group | Trials | Audit | Shift | Invalid audit/shift | Isolated calls | Seconds |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    def fmt(a): return f"{a['correct']}/{a['total']}"
    for r in s["groups"]:
        a,b=r["audit"],r["shift"]
        lines.append(f"| {r['engine']} | {r['group']} | {r['trials']} | {fmt(a)} | {fmt(b)} | {a['invalid']}/{b['invalid']} | {r['calls']} | {r['seconds']} |")
    lines+=["","## Per-task paired results (audit / shift)","","| Task | V8 | V1 | V3 | V4 | Flat | No composition | Majority | Zero | Nearest |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for row in s["tasks"]:
        def field(e):
            return " / ".join(fmt(row[e][k]) for k in SPLITS) if e in row else "—"
        lines.append("| "+row["task"]+" | "+" | ".join(field(e) for e in ("V8","V1","V3","V4","flat","no_comp","majority","zero","nearest"))+" |")
    lines+=["","## Performance gates",""]
    for g in s["gates"]:
        lines.append(f"- {'PASS' if g['passed'] else 'FAIL'} {g['name']}: {g['correct']}/{g['total']} vs baseline {g['baseline_correct']}")
    lines+=["",s["interpretation"],"",f"Missing: {s['missing']}; errors: {s['errors']}."]
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--candidate-sha",required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    s=summarize(a.input,manifest(),a.candidate_sha)
    write_json(a.output/"summary.json",s)
    md=markdown(s)
    (a.output/"summary.md").write_text(md,encoding="utf-8")
    print(md)
    return 0 if s["complete"] else 1

if __name__=="__main__":
    raise SystemExit(main())
