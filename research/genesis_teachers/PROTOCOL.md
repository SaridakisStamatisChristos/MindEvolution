# Genesis E — teacher challenge study

The previous two experiments completed with full coverage (Actions
49551436557 and 49565664108). The harder mathematical study found
ordinary/shifted audit totals V1 70/288 and 68/288, V2 30/288 and
37/288, V3 121/288 and 118/288. This motivates investigating structured
worlds, not modifying the historical solvers to fit those results.

## Preregistered design

Use the exact frozen V4 snapshot. Three seeds (101, 211, 307); eight
initial worlds per seed; one call to each of four original teacher modes
(compose, structure, recombine, simulate), at most two challenges per call.
Evaluate each distinct world once per seed. Archive teacher source proposals
as inert JSON; descendants do not run as teachers. No world carries
candidate-written executable host code: the existing trusted law interpreter
supplies cases and answers.

Each world has eight training, eight holdout and eight separate audit cases.
The same initial compact solver is evaluated and allowed one rewrite request
with at most two candidates, 5000 advisory search budget, 15 isolated calls
per world and inherited per-call execution restrictions. Selection is based
on original holdout non-regression and original score ordering, without audit
labels. The selected candidate is evaluated, not installed or reused as a
proposal parent. A training-majority constant output is the nonsynthesis
control. Archive exact source proposals and counterexamples as data.

Record valid/invalid worlds and solver executions, gain, mastery, control
accuracy, holdout-derived credit, structural novelty relative to seed worlds,
JSON tree sizes/depths, call counts and provenance. The original reward formula
is evaluated with one frozen parent; positive credit without positive audit
gain is counted explicitly. This is not a full co-evolution run and cannot
measure sustained improvement, teacher selection or causal teacher superiority.
Generated worlds differ in difficulty from seed worlds. Mode summaries can
share duplicate worlds. Complexity proxies are syntactic, not complexity
theorems. All three seeds are descriptive replicas.

Maximum 48 world trials, 384 selected audit answers, 12 teacher calls and
720 world calls; actual totals may be lower due to duplicates and invalid
worlds. No automatic follow-on campaign. All existing source branches remain
unchanged. No network or host privileges are granted to candidates, and
repository permissions are read-only.

## Evidence contract

Aggregate requires all three pinned reports, exact world hashes, provenance
coverage, disjoint cases, score/counterexample reconciliation and call-budget
compliance. Scientific failures are recorded, not turned into CI failures.
Infrastructure or evidence-integrity failures remain red. Independent
re-evaluation beyond these finite cases is needed before making stronger
scientific claims.
