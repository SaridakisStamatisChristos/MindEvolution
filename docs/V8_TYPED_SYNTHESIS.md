# MindEvolution V8: typed program synthesis

Research branch based on the verified Genesis evidence checkpoint.
The engine is a conventional, fixed, operator-maintained synthesizer,
not a new self-rewriting or self-activating application. It produces
immutable data-only expression trees and evaluates them with a
runtime-typed interpreter. No generated Python, dynamic code evaluation,
tool use, agent persistence, or source promotion is involved.

## Implementation

- Immutable validated AST, type-sensitive equality, explicit path failures,
  detached outputs, bounded JSON values and tree depth/size.
- Breadth-first common input paths through finite nested records/arrays.
- Fixed sequence and supplied graph primitives, pairwise integer basis,
  exact Fraction-based polynomial fitting (degree <=3), threshold XOR,
  piecewise affine fitting and independent output-component synthesis.
- Fixed training-only candidate generation and separate holdout selection.
  Audit is not part of the synthesis API. A finite semantic signature is
  evidence of training behavior, not proof of semantic equivalence.
- Configurable finite training-evaluation budget, feature/path limits,
  output recursion and fitting limits. No neural or LLM dependency.

## Usage

    python -m mindevolution.v8 examples.json

Example JSON:

    {"train":[[{"a":{"b":1}},4],[{"a":{"b":2}},7],[{"a":{"b":3}},10]],
     "holdout":[[{"a":{"b":4}},13]],"audit":[[{"a":{"b":100}},301]]}

Python API:

    from mindevolution.v8 import synthesize, assess
    r = synthesize(train, holdout)
    prediction = r.program.run(new_input)
    evidence = assess(r.program, audit)

The command accepts --budget, --max-path, --no-composition. Use only
finite JSON inputs; unsupported types/operators fail explicitly. Search
is incomplete and no fit guarantees correct generalization. Polynomial
coefficients must be integers; fixed degree and finite features can
miss valid programs. Common training paths may fail on missing fields.
Graph algorithms are supplied primitives, not newly discovered.

## Qualification

See research/v8_qualification/PROTOCOL.md. Correctness CI and matched
historical comparison/ablations are separate. Performance qualification
requires all registered gates; do not infer superiority from green
infrastructure. The seven original editions and Genesis branch are
preserved. No claim of self-improvement, AGI or SOTA.
