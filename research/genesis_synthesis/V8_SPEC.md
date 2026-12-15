# MindEvolution V8 — evidence-driven typed program synthesis research specification

Status: PROPOSED, not implemented, not qualified. This is a fixed, externally maintained synthesis engine for finite computational tasks, not an unrestricted or recursively self-modifying agent. Keep reviewed historical editions unchanged and develop separately only when explicitly commissioned.

## Research objectives

1. Recursive data representation: immutable typed paths over finite JSON records and arrays, explicit missing-field/type errors, fixed depth and node budgets. Compare against frozen V4 on nested scalar and nested sequence tasks, including fresh key names and distractors.
2. Compositional synthesis: typed expression grammar with bounded search; synthesize each output field/position independently and construct a typed record/list expression; score the complete output. Treat scalar affine fitting as a reusable mathematical operation within this fixed algorithm. Test typed equality, alias freedom, empty structures and length changes.
3. Arithmetic synthesis: investigate deterministic polynomial fitting over exact integers, offset-distance basis and conditional expressions. Include nearest-neighbor and constant controls. Require fresh coefficients, sign-balanced and extrapolation tests, and an independent exact reference. No per-task identifier or hidden-label access.
4. Evidence integrity: distinguish training, selection, and sealed audit data; report attempted denominators and invalid evaluations. Retain source hashes, counterexamples, execution budgets, wall time and controls. Compare syntactic and behavioral diversity of fixed DSL expressions, not count repeated source strings as discoveries.
5. Qualification: preserve successful existing tasks, use paired seeds and untouched workloads, report accuracy/cost trade-offs and ablations. Existing reward discrepancy is a measurement limitation; report holdout gain separately from independent audit gain, never tune using sealed audit answers.

## Proposed finite acceptance experiments

- Nested depth 2 and 4: improve over V4 0/48 combined on a fresh matched evaluation; target at least 90% on preregistered variants.
- Structured outputs: improve over V4 0/96 on fresh affine lists and heterogeneous records; target at least 90%.
- Arithmetic: compare against V1/V3, nearest-neighbor and zero control on fresh offset-distance, quadratic, cubic and predicate functions. Report results separately, require no regression on preserved simple baselines within matched finite tests.
- Domains: retain performance on the seven previously solved tasks under new sampling and report failures; the original graph helpers are supplied algorithms.
- Representation and composition ablations: fixed variants with and without recursive paths and component fitting, matched workloads, search limits, and cost measurements.
- Reproducibility: explicit seeds, fixed source versions, independent deterministic reference tests and full artifact ledger.

All targets are proposals, not measured outcomes or guarantees. Any new code is operator-maintained and reviewed, uses bounded typed expressions, and does not mutate its own search implementation, automatically promote generated source, or feed generated code into subsequent proposal parents. No background or automatic follow-on execution.
