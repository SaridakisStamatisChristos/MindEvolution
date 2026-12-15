# MindEvolution V8: typed program synthesis

Research branch based on the verified Genesis evidence checkpoint.
The engine is a conventional, fixed, operator-maintained synthesizer,
not a new self-rewriting or self-activating application. It produces
immutable data-only expression trees and evaluates them with a
runtime-typed interpreter. No generated Python, dynamic code evaluation,
tool use, agent persistence, or source promotion is involved.

Design: bounded recursive paths, exact integer arithmetic, finite
expression grammar, explicit type errors and independent train/selection
and audit evaluation. Graph algorithms are supplied primitives from the
existing trusted laws, not independently discovered algorithms.

The original seven editions and Genesis branch are preserved. See
research/genesis_synthesis/V8_SPEC.md for the evidence-derived objectives.
