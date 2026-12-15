# Genesis B–D: matched integer generalization study

## Parent evidence — campaign A

GitHub Actions run 49551436557 completed all 14 replicas and aggregation.
V1: 96/96; V2: 80/96; V3: 82/96 matched audit cases. V4: 24/32;
V5: 16/16 supplied reference, V6: 8/8 predefined transformation,
V7: 24/24 two predefined alternatives. The last four are not comparable to
the first three, and V6/V7 repeat deterministic architecture hypotheses.
Raw and aggregate artifacts are retained by Actions for 30 days.

The result motivates testing whether symbolic synthesis generalizes better than
the more expressive Python proposal strategies on harder functions.

## Preregistration

Three held-out workload seeds 101, 211, 307, six fixed functions, and exactly
one independent trial per edition/task/seed. All engines begin from their
original frozen bootstrap, never from a previous candidate. Six functions are
affine, cubic, distance with offset, piecewise linear, two-threshold XOR, and
quadratic with three terms. These functions are defined by the investigator,
not invented by agents. Task coefficients are fixed across seeds; inputs vary.

Each function has 16 train and 16 holdout points sampled without replacement
from [-40,40], 16 separate ordinary audit points, and 16 extrapolation points
with every coordinate outside that interval (magnitude 101..300). Audit and
extrapolation labels never enter candidate selection. A nearest-neighbor
predictor using only training examples is a non-synthesis control, in addition
to the original bootstrap baseline. The trusted workload generator and
independent scoring have no candidate code dependencies.

V1 uses its original symbolic synthesis and non-regression rule. For this
study V2 and V3 both use V2's original train/holdout qualification rule,
with at most four source proposals from their respective frozen rewriters.
This isolates proposal strategy differences more closely than the pilot,
but V3 is not being run as a full population or meta-learning campaign.
Search budgets (5000) are advisory for Python and not equal CPU budgets;
isolated call counts and wall-clock measurements are descriptive.

No candidate is imported on the host. Candidate code runs only through the
historical isolated runner. Source bundles are archived as inert JSON. No
unreviewed candidate is activated, used as a new proposal parent, or deployed.
The workflow uses read-only repository access, no persisted checkout
credentials and no candidate network access. No automatic follow-on execution.

## Evidence contract

There are nine independent edition/seed jobs, 54 task trials and 1728
audit/shift case evaluations of selected programs (plus baseline and control).
This is a finite comparative experiment, not 54 cumulative generations.
Record exact source and workload identities, selected and rejected proposal
records, source differences, symbolic node counts, source bytes, execution
requests, runtimes and concrete counterexamples. Exact correctness is the
primary metric. Invalid evaluation counts as zero correct in the attempted-case
denominator, with valid coverage reported separately. Missing or mismatched
reports are integrity failures, whereas low or negative gains are outcomes.
Three seeds are descriptive and not sufficient to support strong claims of
statistical superiority. No claim of emergent intelligence follows.

This study addresses B's workload/accuracy/complexity checks, C's one-step
source evidence, D's controlled comparison and part of G's distribution-shift
measurement. It does not complete the entire master campaign; E/F/H/I/J and
broader independent replication remain to be designed and run.

## Reproduce

On a prepared isolated experimental machine, use an exact historical checkout.

    python research/genesis_generalization/run.py --edition V1 --seed 101 --snapshot /path/to/snapshot --output evidence

Gather nine output directories, then:

    python research/genesis_generalization/analyze.py collected summary

Source proposals in evidence are untrusted; inspect them as data.
