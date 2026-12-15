# Genesis H — architecture and state preservation

Parent evidence: Campaign G, Actions 49609785235, completed 24 task
trials. Ordinary accuracy 169/192; shifted 168/192. Seven tasks
were perfect under distribution shifts, but nested record sum scored
1/24 ordinary and 0/24 shifted, corroborating Campaign F. These are
fixed-root task-selection experiments, not cumulative transfer.

## Preregistered design

Use exact V6 and V7 historical commits, three seeds (101, 211, 307),
and four independent computation objectives (length, maximum, minimum,
sum). Two training arrays distinguish all four operations. Keep the
original root fixed per objective. V6 supplies one predefined architecture
proposal; V7 supplies two predefined architecture variants (function
router and class router). Both run the historical proposer on training
episodes only. Neither candidate is staged, approved or activated;
neither becomes a later proposal parent. This tests the supplied templates,
not spontaneous invention or multi-generation improvement.

Each suite contains four training events, four holdout events and eight
audit events across two episodes. An independent reference model builds
typed memory and computation expectations. Include legacy migration,
missing keys, nested JSON objects, Boolean versus integer values and key
overwrites. Before proposals, insert one persistent record into the
original application, pin the exact live checkpoint and independently
evaluate seven unseen live events against both old and proposed sources.
The historical external qualification (including finite non-regression
and migration) is invoked without activation. Compare logical record
contents before and after migration, and after the unseen sequence.
These live events are outside the suite and never shared with the
proposal generator.

Maximum 36 proposal evaluations (12 V6, 24 V7), 252 independent
live-event outcomes, plus historical qualification. V7 variants share
the same reviewed parent/checkpoint. Three seeds vary state contents
and holdout/audit inputs, not architecture templates. Repeated source
identities are explicitly counted; these are not distinct innovations.

## Evidence contract

Aggregate requires all six pinned reports, exact workload identities,
source bundle hashes, reconciled architecture diffs and typed live-state
checks, and unchanged active source/state for every trial. Invalid
candidate executions are scientific outcomes rather than infrastructure
failures. The workflow also runs the existing controller fixture tests
for stale proposals, regression rejection, requalification, review and
rollback; those use a test double, not automatic activation of actual
candidate source. No claim of comprehensive migration correctness,
security certification or spontaneous architecture discovery.

All candidate code executes only in the inherited isolated runner.
Archived source is inert data; no host imports, repository write
permissions or automatic subsequent experiments. Existing source editions
remain unchanged. Artifacts expire after 30 days.
