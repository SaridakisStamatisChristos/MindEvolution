# Genesis G — cross-domain distribution-shift study

Campaign F (Actions 49574562261) completed 36 trials, 144/288 correct.
Depth 0 and 1: 24/24 each; depth 2 and 4: 0/24 each. Array sums at widths
2, 4, 8 and 16: 24/24 each. All four structured affine output scales:
0/24 each. The findings motivate testing generalization across domain types,
not changing the frozen V4 implementation.

## Preregistered design

Three seeds, eight fixed tasks, one trial per task/seed, original compact
V4 root. Each trial has eight training, holdout, ordinary audit and shifted
audit cases. Sampling is deterministic and disjoint. Both audit splits stay
outside training and selection. Independent reference implementations are
cross-checked against the trusted V4 law interpreter. The majority output
from training is a nonsynthesis control.

| Task | Training domain | Shift |
|---|---|---|
| Array reverse | Length 3–6, values -20..20 | Length 10–16, values -300..300 |
| Elementwise square | Same | Same |
| Positive filter | Same | Same |
| Text reverse | Length 4–8, alphabet abcdef | Length 12–18, alphabet XYZ012 |
| Record sum | Two fields, values -20..20 | Values -300..300 |
| Nested record sum | Two nested fields, short array | Longer, larger-magnitude array |
| Shortest path | 8-node random directed graph | 16-node graph |
| Normal-play DAG game | 8-node forward DAG | 16-node forward DAG |

The shortest-path reference uses lexicographic neighbor order and the
game reference uses a recursive winning-state oracle. Both functions
are already available as helpers in the solver bootstrap. Their use
is evidence of selecting and generalizing known operations, not
independent discovery of graph algorithms.

One isolated rewrite request, at most two proposals, same 5000 advisory
search budget and historical holdout non-regression/score order as
Campaigns E and F. Each selected program is evaluated on both audit
splits. No unreviewed candidate is activated, transferred to another
task, or used as a proposal parent. This tests adaptation across domains
and distribution shift within a task, not cumulative cross-domain
knowledge transfer. No automated subsequent campaign.

24 trials, 192 ordinary and 192 shifted selected audit cases, 19
isolated requests per trial maximum. Record exact source/workload
identities, all observed answers, controls, failures, and coverage.
Invalid predictions count as zero correct in the attempted-case
denominator and are separately reported. Infrastructure/identity/
coverage failures remain red. Three seeds are descriptive.

All seven historical editions remain unchanged. Candidate bundles
are archived as inert data, run only in inherited isolated containers,
and never imported on the host. Repository access is read-only.
Artifacts expire after 30 days.
