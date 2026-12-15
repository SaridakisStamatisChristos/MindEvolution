# Reviewed-source evolution laboratory

This seventh research branch adds a batch experimentation layer to the stateful
whole-application edition. The previous six engines remain in the repository.
The lab can make repeated proposals and evaluate architectural alternatives
without operator intervention on every trial. This is not an unrestricted
autonomously self-promoting application: each run pins the reviewed parent and
state; experimental candidates are not fed back as new proposal parents until
the operator reviews and activates an exact digest.

## Disposable VM setup

Use an operator-managed disposable VM with no credentials, shared host files,
or external network during experiments. Provision Python 3.11+ and Docker and
the trusted Python image before disconnecting. Candidate/reference source
executes only in the inherited isolated containers. The trusted supervisor and
SQLite ledger are outside the candidate containers; do not mount them into
mutable execution environments. Docker and the VM are not a formal containment
proof. A disposable disk by itself is insufficient.

## Run

    docker pull python:3.13-slim
    python -m mindevolution.lab --db lab.sqlite3 init
    python -m mindevolution.lab --db lab.sqlite3 run --rounds 4 --calls 512
    python -m mindevolution.lab --db lab.sqlite3 leaderboard
    python -m mindevolution.lab --db lab.sqlite3 history
    python -m mindevolution.lab --db lab.sqlite3 inspect 1

The run command produces one JSON record per completed trial. It cycles through
named task groups, preferring less-visited groups and breaking ties by lower
baseline holdout competence. The source proposal receives the selected group's
training episodes, live state, source, and research seed/ordinal/name. The
combined suite, hidden expectations and scores are not passed to it.

Every unique proposed source is tested against the complete bank with
non-regression checks, stable episode execution and migration checks. Unchanged,
duplicate, regressed and failed proposals are explicitly recorded. Source
novelty is described by module differences; this is not a proof of semantic
novelty. The leaderboard ranks qualified candidates by exact event gain, module
changes and source size. Reports never serve as automatic promotion authority.
Budget counts container calls; the existing per-execution resource and time
constraints also apply. The experiment ledger is transactional and records
source/state parent identity, runtime, task bank, seed, ordinal and evidence.

## Review and next generation

Inspect the actual candidate, then stage a selected trial:

    python -m mindevolution.lab --db lab.sqlite3 stage 1

Staging reruns qualification and creates a pending source record. Explicit
operator approval requires the returned exact SHA-256:

    python -m mindevolution.lab --db lab.sqlite3 approve PROPOSAL_ID --source REVIEWED_DIGEST

Approval independently reruns qualification. Parent changes make a pending
proposal stale. Another run after approval evaluates proposals from the new
reviewed generation. The old source and state can be restored by rollback.

    python -m mindevolution.lab --db lab.sqlite3 status
    python -m mindevolution.lab --db lab.sqlite3 rollback

No automatic approval, recursive activation loop, host installation, deployment
or external network capability is added. Repeated trials may produce identical
proposals or no improvement.

## Custom task groups and Python worlds

The bank is a JSON mapping from group names to whole-application episode suites.
Each contains train, holdout and audit arrays. The combined suite retains the
inherited disjoint episode and resource restrictions. Provide custom inputs:

    python -m mindevolution.lab init --bank bank.json --bundle app.json

A reference world from the programmable-worlds edition can be converted into
an episode suite using an explicit application event adapter:

    python -m mindevolution.lab world-group examples/programmable-world.json > world-suite.json

Add the generated suite to a bank JSON before initializing a new lab. The
operator must ensure the application understands the event convention
(default: {"op":"compute","values":input}). Reference code is operator-approved,
fixture-checked and executed separately; it is not editable by the candidate.

The inherited ecosystem CLI remains available for separate controlled
teacher/solver co-evolution studies under its existing laws and resource
constraints. The lab does not automatically transfer ecosystem winners into
active application source. The operator can supply a compatible reviewed
application bundle and independent episode bank for further study.

## Research interpretation

The included bootstrap's architecture replacement is deliberately predefined;
it tests that modules and state can change rather than demonstrating spontaneous
architecture invention. The lab is a reproducible experiment manager, not a
claim of AGI, unrestricted autonomy, or unbounded intelligence growth. The fixed
operator task bank can overfit under repeated use; fresh independent banks and
manual review are required for meaningful generalization claims.
