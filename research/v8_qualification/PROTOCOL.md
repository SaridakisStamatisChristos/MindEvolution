# V8 qualification v1

The Genesis evidence checkpoint is 06f072a7. Frozen V1, V3 and V4
references are identified in manifest.json. V8 and ablation snapshots
are the exact current candidate SHA. Three preregistered seeds
401, 503, 607; 26 tasks per seed: ten integer tasks, four nested tasks,
five composition tasks, seven domain tasks. 213 matched/ablated task
trials across 18 engine/seed replicas. Each arithmetic split has 16
examples; other splits have eight. Ordinary and shifted audits are
disjoint from training/holdout. Task names and hidden labels are not
inputs to synthesis. Workloads are generated in a trusted harness;
this is a held-out evaluation convention, not a cryptographic secrecy
claim. Fresh fields and coefficients vary by seed.

V8 generates only data-only expression trees via fixed search. Flat
ablation caps input paths at one edge. No-composition ablation disables
output construction. V1 uses original symbolic synthesis and
qualification; V3 uses original Python proposal with the common V2
selection contract as in Genesis B–D; V4 uses original compact solver
and selection as in E–G. Historical source proposals are independently
evaluated in inherited isolated containers, never activated or reused
as proposal parents. CPU work differs despite the common advisory
budget. Compare wall time and isolated call counts descriptively.

Controls: majority and zero on every task; nearest neighbor on
arithmetic. All observations, identities, selected DSL trees, source
bundles as inert data, and execution metrics retained for 30 days.
Aggregate checks paired workload and report coverage, scores,
controls, budget, and independent DSL replay. Performance gates:
nested and composition each >=90% on both audit splits and strictly
better aggregate count than matched V4; each preserved task must
match or exceed the best applicable frozen baseline on each split.
Arithmetic harder-task outcomes reported separately, including failure.
Performance red is a scientific finding and does not invalidate
complete evidence. No automatic follow-on campaign or deployment.
