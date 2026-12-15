# Programmable worlds

This edition removes the fixed trusted world-law grammar from an additional
operator-approved assessment interface. Reference samplers and reference answers
can be written in ordinary multi-module Python, including loops, classes, graph
algorithms, numerical calculations, and finite simulations. Structured JSON is the
input/output interchange. All previous engines are preserved.

It is not a no-limits autonomous runtime. Arbitrary reference programs are selected
by the operator, with explicit independent fixtures; the evolutionary populations
cannot replace the reference, qualification controller, or runtime restrictions.
Reference code and candidate code execute in separate disposable containers under
the existing network, memory, process, timeout, and source/wire limits. No host
execution fallback is introduced. Use a disposable VM for hostile code.

## Usage

    docker pull python:3.13-slim
    python -m mindevolution.programmable examples/programmable-world.json examples/programmable-solver.json

A world JSON file contains a reference genome with agent.py exposing
sample(seed, count) and answer(x), plus fixtures in [input, expected] form.
A solver genome exposes solve(x) and rewrite(context), as in the structured
ecosystem protocol. The assessor tests operator fixtures, repeats sampling,
checks disjointness and independently evaluates both directions of the reference
and candidate batches. Reports contain reference/fixture identity, runtime identity,
suite identity, candidate identity and separate training, holdout and audit scores.

This is a manual assessment tool; no candidate source is automatically promoted or
deployed. The sampler must return unique inputs disjoint from the operator fixtures.
Fixtures cannot establish universal correctness; independent review and external
test data are still needed. Exact canonical JSON equality is used. Deterministic
repeated batches do not prove all-input determinism or formal correctness.
