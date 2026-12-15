# Whole-application evolution

This independent research backend extends source rewriting to a complete stateful
application bundle. The entry point, routing, solver, memory representation,
internal evaluation strategy and proposal generator are all mutable Python.
Source proposals may replace, add or delete modules. The external runner,
review/activation supervisor and operator-provided evidence are not mutable.

A disposable disk does not prevent code from reaching the rest of a computer or
network. Use a disposable VM or dedicated isolated lab system without credentials
or shared host files. The existing runner remains non-root, network-disabled,
read-only apart from ephemeral scratch space, and resource limited. There is no
host-execution fallback. Docker does not provide a formal security guarantee.

## Run

    docker pull python:3.13-slim
    python -m mindevolution.wholeapp --db lab.sqlite3 init
    python -m mindevolution.wholeapp --db lab.sqlite3 act '{"op":"put","key":"persistent","value":42}'
    python -m mindevolution.wholeapp --db lab.sqlite3 propose

The proposal command executes the active application's own proposal generator in
isolation and stages a complete replacement bundle if it passes external
non-regression checks. It does not activate that bundle.

Review the returned proposal ID, exact source digest, changed modules, and
migrated state:

    python -m mindevolution.wholeapp --db lab.sqlite3 inspect 1

After reviewing the actual source, an operator may explicitly approve the exact
candidate using the displayed SHA-256 digest:

    python -m mindevolution.wholeapp --db lab.sqlite3 approve 1 --source REVIEWED_SOURCE_DIGEST

Approval re-executes the full independent suite and the migration checks. Any
intervening state change invalidates the pending proposal. No automatic source
activation, host installation, external deployment or permission expansion is
implemented.

    python -m mindevolution.wholeapp --db lab.sqlite3 status
    python -m mindevolution.wholeapp --db lab.sqlite3 export
    python -m mindevolution.wholeapp --db lab.sqlite3 history
    python -m mindevolution.wholeapp --db lab.sqlite3 rollback

Rollback restores both source and state at the preceding checkpoint.

## Custom application contracts

Supply your own complete source JSON and an independent suite:

    python -m mindevolution.wholeapp init --bundle app.json --suite suite.json

The source bundle maps relative Python module paths to UTF-8 Python source.
The mutable entry point, agent.py, exposes:

- initial() -> JSON state
- migrate(old_state) -> JSON state
- step(state, event) -> (new_state, output)
- propose(context) -> complete replacement source mapping

Only source, live state and training episodes enter the proposal context.
Independent holdout and audit expectations remain in the host suite. Each
episode contains events and expected output arrays, optionally with a legacy
state passed through migrate before execution. Qualification repeats each
episode in fresh containers and checks exact canonical JSON outputs, including
state consistency between repeated runs. The candidate must preserve every
previously correct event result. A staged source change with equal accuracy
requires the same review as an improved one.

The demonstration starts with a memory application that cannot compute sums.
Its rewriter selects a computation from training examples, replaces the entry
point, memory schema, internal evaluator, policy and rewriter, deletes the old
scheduler and creates a new router. A migration preserves stored records. The
new rewriter is executable in subsequent proposal cycles.

The experiment does not demonstrate unbounded intelligence or general
architecture invention. The bootstrap includes a predefined illustrative
architecture transformation; custom applications can implement different
proposal strategies. The external interface, source/wire budgets, finite
state limits, runtime identity and isolation remain. Migration fixtures can
check known behaviors, but deterministic migration does not prove semantic
preservation of arbitrary state. Inspect migrated state and design meaningful
independent fixtures for each experiment.
