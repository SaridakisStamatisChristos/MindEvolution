# Co-evolution ecosystem

This branch adds a fourth independent engine. The earlier DSL, Python source-rewriting,
and open-ended campaign modules are retained. The ecosystem does not use a fixed list
of task families or a difficulty ladder.

## Run

Python 3.11+ and a local Docker installation are required for real candidate execution.

```sh
docker pull python:3.13-slim
python -m mindevolution.ecosystem --db ecosystem.sqlite3 init --calls 120 --population 2
python -m mindevolution.ecosystem --db ecosystem.sqlite3 run --rounds 20
python -m mindevolution.ecosystem --db ecosystem.sqlite3 status
python -m mindevolution.ecosystem --db ecosystem.sqlite3 history
python -m mindevolution.ecosystem --db ecosystem.sqlite3 export > state.json
python -m mindevolution.ecosystem --db ecosystem.sqlite3 rollback
```

The CLI streams one JSON result per completed generation. Each generation is
transactional; restarting resumes the last committed checkpoint. Increase `--calls`
at initialization to allocate more container executions per generation and therefore
permit larger populations. The budget counts calls, not measured CPU time. The
existing Docker timeout, image identity, memory, process and network constraints
remain in force. There is no host-execution fallback. Docker is not a formal
security boundary; operate experiments on a dedicated machine or disposable VM.

## Architecture

- **Solver organisms:** multi-module Python source bundles with `solve(x)` and
  `rewrite(context)`. Inputs and outputs are bounded JSON values, not just integers.
  Rewrites may replace the whole bundle. Only training examples, an opaque task
  label and a rewrite seed are provided to the solver.
- **Teacher organisms:** Python source bundles with `invent(context)`, returning
  world genotypes and rewritten teacher source bundles. Seed teachers compose
  outputs, lift rules into new input structures, recombine two worlds, and evolve
  simulation rules. Teacher credit comes from actual holdout improvement relative
  to the strongest evaluated parent, with an independent-audit mastery bonus.
  Exploration slots give new teacher source genomes a chance to compete.
- **World genomes:** compositional JSON schemas and rules. They describe a sampling
  distribution and an executable reference semantics, not an arbitrary teacher
  scoring function. New compositions can mix arrays, strings, records, numbers,
  predicates, graph tasks, games, and state transitions. The trusted interpreter
  supports lexical map/filter/fold/iterate, conditionals, arithmetic, sequence
  operations, graph planning and acyclic normal-play game moves. All calculations
  are finite and resource checked. A world is accepted for competition only if
  sampled inputs/outputs are diverse and reference evaluation succeeds.
- **Emergent curriculum:** the current learner's performance, world visitation
  pressure, structural novelty and teacher-generated proposals determine the
  competence frontier. There is no prescribed family order or fixed number of
  levels. Seed worlds are initial conditions, not an exhaustive domain list.
- **Population selection:** task-local quality and behavioral novelty preserve
  different solutions. Population targets grow or shrink in response to performance
  and resource utilization, within a resource-derived capacity. The learner is
  never replaced merely because a candidate wins a task.
- **Independent meta-evolution:** paired equal-budget adaptations on a distinct
  world and fresh disjoint examples measure improvement in learning. Promotion
  requires valid trials, non-regression in final accuracy, and strictly larger
  adaptation gain. No claim is made that every generation promotes a learner.
- **Cumulative discoveries:** perfect holdout and independent audit results are
  archived as full source bundles; complete donor genomes and callable donor
  policy modules are tested again on new worlds. Imported support modules are
  preserved where compatible. A recombined candidate receives a proposal
  opportunity even if its current task score is weak.
- **Persistence:** SQLite checkpoints contain both populations, world genotypes,
  archive, counters, configuration and pinned runtime image identity. Canonical
  hashes detect accidental state corruption, not malicious database owners.
  Reports record ancestry, independent evidence digests, failures and call budgets.

## World format

```json
{
  "schema": ["array", ["int", -20, 20], 2, 8],
  "rule": ["fold", ["input"], ["literal", 0],
           ["add", ["var", "acc"], ["mul", ["var", "item"], ["var", "item"]]]]
}
```

This genotype computes a sum of squares. A teacher can embed it inside a record,
combine it with another genotype, or use its result as the initial state for a
simulation. Rules and schemas are data interpreted by trusted code. They cannot
invoke arbitrary Python on the host.

## Limits and scientific interpretation

The compositional law grammar is a finite set of trusted primitives. It permits
new combinations, not unrestricted new host-side semantics. JSON values, AST depth,
numeric magnitude, graph size, transition horizon, source bundle size, per-generation
execution counts and oracle fuel have explicit operational limits. Teacher-proposed
reference rules are sample-validated, not formally proven total over all possible
inputs. Deterministic canonical equality is the primary fitness criterion;
structured distance is only a selection tie-break. Graph paths and game moves
use canonical tie-breaking, not all equally valid alternative outputs.

The default solver's initial synthesis operators are deliberately modest and can
fail on novel tasks. The agent can rewrite its Python learning code, but no
unbounded intelligence, guaranteed progress, formal sandbox security, or scientific
superiority is claimed. Meta-promotion concerns the whole source learner and is
empirical on sampled worlds, not a proof of universal improvement.
