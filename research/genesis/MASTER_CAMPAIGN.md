# MindEvolution Genesis — Master Experimental Research Campaign v1.0

## Objective

Measure the existing seven research editions rather than add new self-modification capabilities.
Distinguish successful execution, improved task accuracy, architecture changes and actual
learning generalization. No AGI or state-of-the-art claim follows from a green workflow.

## Preregistered pilot (A1–A5)

The manifest pins seven historical source commits, two seeds (17 and 83), finite per-task
budgets and independent snapshot checkouts. V1–V3 have matched integer inputs and audit
labels, but equal advisory search budgets do not imply equal computational work.
V4 observes initial and teacher-generated worlds from a single teacher call and single-step
solver adaptation from a fixed root. V5 compares a null baseline with a supplied reference
solver, not a learned solver. V6 stages a predefined architecture transformation.
V7 compares two predefined alternatives without activation. Seeds change sampling where
supported; V6's deterministic demonstration is a repeatability check, not an independent
learning replicate. V7's supplied alternatives are not stochastic architecture discovery.

Generated source is never imported on the host. Existing isolated non-root,
network-disabled, resource-limited Docker execution is retained. The campaign uses
read-only repository permissions, credential-free checkouts and no automatic source
activation or recursive promotion. Run artifacts contain untrusted candidate source as
data; do not execute or import them outside the experiment boundary.

The workflow executes 14 edition/seed jobs and one aggregate. Missing, duplicate or
incorrectly pinned reports are integrity failures. Invalid individual evaluations and
zero or negative gains are scientific outcomes recorded separately. All jobs use
the same Python minor version; Docker image identity is recorded, not asserted to
be identical across hosts or future pulls. Timing is descriptive wall time only.
Artifacts expire after 30 days unless separately preserved. No artifact triggers
an automatic follow-on campaign, and no experimental database is automatically
resumed into a recursive source-generation loop.

## Campaign gates (50 planned subcampaigns)

Only the pilot is authorized for execution by this implementation. Later entries are
research design checkpoints, not claimed executed experiments. They require a separate
decision after reviewing the pilot and a suitable finite, independent protocol.

| Campaign | .1 | .2 | .3 | .4 | .5 |
|---|---|---|---|---|---|
| A Baselines | Snapshot identity | Common tasks | Edition-specific tests | Two-seed replication | Evidence aggregation |
| B Symbolic discovery | Workload catalog | Constant baseline | Exactness audit | Expression complexity | Failure taxonomy |
| C Source proposals | Pinned parent | Independent labels | Source diff | Invalid candidates | Reproducibility |
| D Learning measurement | Define gain | Matched tasks | Frozen controls | Uncertainty | Negative evidence |
| E Co-evolution observation | Teacher outputs | Rule validity | Solver baseline | Diversity metrics | Credit audit |
| F Complexity | Input structure | Rule depth | Output structure | Cost accounting | Counterexamples |
| G Generalization | Unseen samples | Distribution shifts | Reference fixtures | Transfer controls | Leakage review |
| H Architecture | Module diff | Migration fixtures | State retention | Reviewed alternatives | Regression audit |
| I Longitudinal analysis | Historical checkpoint inventory | Stagnation indicators | Duplicate rates | Resource trends | Review stop criteria |
| J Scientific analysis | Evidence reconciliation | Matched comparisons | Limitations | Reproducibility package | Research report |

The initially discussed 100/1,000/10,000-trial scale is not launched. Pilot
evidence must determine whether more independent finite evaluations are justified.
Repeated evaluations of identical deterministic hypotheses must not be counted as
new evolutionary generations. No pooled ranking across incomparable domains.

## Run locally

Use an operator-managed isolated lab VM and pre-provision Python/Docker. Checkout
a pinned historical snapshot separately; run the campaign driver against it with
an edition and seed from the manifest.

    python research/genesis/pilot.py --edition V1 --seed 17 --snapshot /path/to/snapshot --output evidence

Gather all 14 evidence directories, then run:

    python research/genesis/analyze.py collected summary

GitHub Actions runs this fixed pilot on the research branch; the workflow summary
and downloadable raw and aggregate artifacts are the authoritative experiment record.
