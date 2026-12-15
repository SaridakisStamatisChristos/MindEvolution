"""Paired, equal-budget meta-learning experiments on fresh tasks."""
from __future__ import annotations

from dataclasses import dataclass

from ..pyrewrite.runner import RunError
from ..pyrewrite.genome import Genome
from .population import checked_solve,evaluate,external_score

def proposals(runner,genome,task,*,budget,seed,revision=0,limit=4):
    if not 1<=limit<=4 or not 32<=budget<=10000:
        raise ValueError("invalid proposal budget")
    # Only training data and training performance go into the mutable agent.
    outputs = checked_solve(runner,genome,tuple(c.inputs for c in task.goal.train))
    if len(outputs)!=len(task.goal.train):
        raise RunError("invalid training output count")
    errors = tuple(abs(y-c.expected) for y,c in zip(outputs,task.goal.train))
    # Task keys encode the procedural seed; never reveal them to mutable code.
    # This opaque label is intentionally independent of hidden evidence.
    context = {"files":genome.data(),"goal":"current-task","train":task.goal.data()["train"],
               "revision":revision,"train_score":{"correct":sum(e==0 for e in errors),
               "total":len(errors),"absolute_error":sum(errors),"source_bytes":genome.byte_size},
               "search_budget":budget,"seed":seed}
    result = runner.rewrite(genome,context)
    if len(result)>4 or any(type(g) is not Genome for g in result):
        raise RunError("invalid proposals")
    unique = {}
    for g in result[:limit]:
        if g.digest!=genome.digest:
            unique.setdefault(g.digest,g)
    return tuple(unique.values())

def learning_trial(runner,genome,task,*,budget,seed,limit=2):
    """Measure before/after adaptation; external labels never guide adaptation."""
    try:
        initial = evaluate(runner,genome,task)
        before = external_score(runner,genome,task)
    except (RunError,ValueError) as exc:
        return {"valid":False,"reason":str(exc)[:160],"before":0,"after":0,
                "gain":0,"total":len(task.external),"proposals":0}
    best = initial
    attempted = 0
    rewrite_valid = True
    try:
        candidates = proposals(runner,genome,task,budget=budget,seed=seed,limit=limit)
    except (RunError,ValueError):
        candidates = ()
        rewrite_valid = False
    for candidate in candidates:
        attempted+=1
        try:
            score = evaluate(runner,candidate,task)
        except (RunError,ValueError):
            continue
        if score.no_regression(initial) and score.key>best.key:
            best=score
    try:
        after=external_score(runner,best.genome,task)
    except (RunError,ValueError) as exc:
        return {"valid":False,"reason":str(exc)[:160],"before":before["correct"],"after":0,
                "gain":-before["correct"],"total":before["total"],"proposals":attempted}
    return {"valid":rewrite_valid,"before":before["correct"],"after":after["correct"],
            "gain":after["correct"]-before["correct"],"total":after["total"],
            "proposals":attempted,"winner":best.genome.digest}

def compare_learners(runner,incumbent,challenger,tasks,*,budget,seed,limit=2):
    """Require paired non-regression and strict aggregate learning gain."""
    if not tasks:
        raise ValueError("meta tasks required")
    records=[]
    for i,task in enumerate(tasks):
        a=learning_trial(runner,incumbent,task,budget=budget,seed=seed+i,limit=limit)
        b=learning_trial(runner,challenger,task,budget=budget,seed=seed+i,limit=limit)
        records.append({"task":task.key,"incumbent":a,"challenger":b})
    valid=all(row["incumbent"]["valid"] and row["challenger"]["valid"] for row in records)
    a_gain=sum(row["incumbent"]["gain"] for row in records)
    b_gain=sum(row["challenger"]["gain"] for row in records)
    nonregression=all(row["challenger"]["after"]>=row["incumbent"]["after"] and
                      row["challenger"]["gain"]>=row["incumbent"]["gain"] for row in records)
    return {"accepted":valid and nonregression and b_gain>a_gain,"valid":valid,
            "nonregression":nonregression,"incumbent_gain":a_gain,"challenger_gain":b_gain,
            "budget_per_trial":budget,"proposal_limit":limit,"trials":records}
