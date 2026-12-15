# Genesis F — controlled structural scaling

Campaign E (Actions 49572556312) completed 47 of 48 world evaluations:
initial worlds 168/192 correct, generated 80/184 correct, with one invalid
generated world. Ten generated trials reached 8/8 independent accuracy.
One positive credit without audit gain was observed. This motivates a
controlled representation/structure study, not a reward or solver change.

Use frozen V4 at the manifest SHA. Three seeds and twelve workloads per
seed: projection depth 0,1,2,4 (same scalar+1 function through nested
records); input width 2,4,8,16 (sum of array); output composition 1,2,4,8
(list of distinct affine offsets). Inputs share latent samples or prefixes
within each axis. The axes are deliberately different workload families;
changes within an axis are interpretable, not a cross-axis causal claim.
Output composition measures number of simultaneous expressions, not recursion.

Each workload has eight disjoint train, holdout and audit cases. The
investigator-generated answers are cross-checked against the trusted V4
law interpreter. Each trial starts from the same frozen compact solver,
runs one rewrite request, evaluates at most two proposals and applies
V4 holdout non-regression and score ordering. No candidate becomes another
proposal parent. Independent audit labels are excluded from selection.
The majority predictor is a nonsynthesis control.

Maximum 36 trials and 288 selected audit answers; 15 isolated requests per
trial, existing runtime limits retained. Reports preserve exact cases,
observed answers, source digests and inert source proposals, failed calls
and coverage. All axes use the same search budget, not equal realized CPU
cost. Green means verified execution/coverage, not successful learning.
No autonomous evolution, host execution or promotion is enabled by this
study. Structural scales do not establish asymptotic complexity or SOTA.

Artifacts expire after 30 days. All seven original editions remain frozen.
