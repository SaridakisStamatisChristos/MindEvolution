# MindEvolution

An offline, CPU-capable research agent that modifies its own executable integer-expression capability programs. Inspired by the archived Mind Evolution Framework. This is not consciousness, AGI, unrestricted Python rewriting, or a claim of state-of-the-art benchmark performance.

## Run

Python 3.11+; no runtime dependencies.

    python -m mindevolution --db mind.sqlite3 demo --budget 5000
    python -m mindevolution --db mind.sqlite3 status affine
    python -m mindevolution --db mind.sqlite3 act affine 9
    python -m mindevolution --db mind.sqlite3 evolve affine --seed 23
    python -m mindevolution --db mind.sqlite3 history affine
    python -m mindevolution --db mind.sqlite3 rollback affine

Register a new goal from JSON (disjoint input vectors required):

    {"name":"double","train":[[[1],2],[[3],6]],"holdout":[[[4],8],[[9],18]]}

    python -m mindevolution register goal.json
    python -m mindevolution evolve double

A cycle schedules underperforming goals and transfers compatible learned expression trees between goals. A pipeline composes active capabilities sequentially (subsequent stages must accept one integer).

## Architecture

User examples -> immutable goal -> bounded candidate search -> independent qualification -> transactional promotion -> executable agent -> reflection / rollback.

Search combines bounded enumeration, semantic deduplication, ranked elites, a small quality-diversity archive, subtree mutation/crossover and inter-capability transfer. Fitness measures exact answers, absolute error and program size. Promotion independently recomputes both splits, rejects any per-example regression and requires a strict overall improvement. The holdout is not passed to search; repeated selection against a fixed holdout can still overfit it. Use genuinely new external test sets for research claims.

The agent changes persisted programs, not its evaluator, host permissions or Python runtime. The expression language has bounded integer operations, structural size/depth limits and no file, shell, network or dynamic imports. SQLite provides atomic changes, historical revisions and rollback. Hashes detect accidental content corruption, not malicious database owners. Do not treat SQLite as a tamper-proof ledger.

## Tests

    python -m unittest discover -s tests -v

## Research foundations

- FunSearch, Nature 625, 468–475 (2024), DOI 10.1038/s41586-023-06924-6.
- Mouret and Clune, Illuminating search spaces by mapping elites (2015), arXiv:1504.04909.

The implementation uses these ideas in a deliberately small domain; it does not reproduce those systems or their published results.

## Embodied simulation

    python -m mindevolution world-demo

A finite transition-world adapter derives a curriculum by reverse reachability, synthesizes an action policy, evaluates complete rollouts independently of example accuracy and rejects policies that regress previously successful trajectories. The line-world demo uses two actions and a signed observation. Other finite worlds can be supplied through the Python World API. This is model-based policy synthesis, not open-world reinforcement learning. Boolean predicate composition is supported by the program grammar.

## Open-ended evolution research

The separate open-ended campaign engine adds procedural tasks, population competition, novelty, adaptive difficulty, cross-family source transfer and paired meta-learning gates. See [the research guide](docs/OPEN_ENDED_EVOLUTION.md).

    docker pull python:3.13-slim
    python -m mindevolution.openended init
    python -m mindevolution.openended run --rounds 6

## Co-evolution ecosystem research

A fourth engine evolves both computational worlds and Python solver/teacher populations.
See [the ecosystem guide](docs/COEVOLUTION_ECOSYSTEM.md).

    docker pull python:3.13-slim
    python -m mindevolution.ecosystem init
    python -m mindevolution.ecosystem run --rounds 20

## Programmable worlds

Operator-approved Python reference worlds support arbitrary Python algorithms within the existing isolated runtime and structured-data protocol. See [the programmable worlds guide](docs/PROGRAMMABLE_WORLDS.md).

## Whole-application evolution

Stateful application source proposals can replace internal architecture and migrate memory under an external review and qualification protocol. See [the whole-application guide](docs/WHOLE_APPLICATION_EVOLUTION.md).

## Reviewed-source evolution laboratory

Batch architecture trials across operator-approved task groups, with persistent evidence, independent qualification and explicit reviewed activation. See [the laboratory guide](docs/AUTONOMOUS_EVOLUTION_LAB.md).
