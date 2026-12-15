# Open-ended Python evolution campaign

The original DSL and Python source-rewriting backends remain available. This branch adds a persistent population research engine on top of the existing DockerRunner. Candidate Python has the same language freedom and execution boundaries as the source-rewriting edition. No host permissions, networking, credentials, supervisor code or hidden evidence are given to mutable agents.

## Six mechanisms

1. Procedural environment stream: deterministic, seed-separated affine, polynomial, distance, predicate, piecewise and finite 2D navigation tasks. Each task has 16 training, 16 holdout and 16 disjoint audit cases. Navigation additionally evaluates complete trajectories.
2. Populations: the incumbent global learner plus task-local competitors and transferred archive genomes generate bounded sets of children. Lineage, attempted evaluations, failures and selected source digests are recorded.
3. Novelty: retain the quality champion and alternate Hamming-distance behavioral novelty with quality selection on the current training signature. This is local novelty selection, not global semantic novelty across incomparable tasks.
4. Curriculum: round-robin families, independently tracked difficulty 1–8, and two consecutive perfect external results within a family before increasing its level. Navigation also requires all rollout starts to succeed.
5. Cumulative knowledge: archive successful source genomes in family/difficulty niches, reuse same- and cross-family donors, and recombine computational modules while preserving the receiving rewriter. All transfers are evaluated before selection; compatibility is not assumed.
6. Meta-evolution: compare a proposed changed source strategy with the incumbent on separate procedurally generated tasks, using the same advisory search budget, hard per-execution limits and proposal cap. Each trial measures independent external accuracy before and after a learning step. Promote the global learner only when valid paired results show no regression in either final accuracy or learning gain, and aggregate gain strictly increases. The promoted (or retained) learner is then audited on another task not used for selection.

The initial population uses multiple source strategies (beam composition, predicate composition, conditional composition). The mutable bootstrap can generate candidate programs and rewrite its own strategy selection and depth. User-provided complete Python bundles may replace every module; the host checks only outcomes and protocol limits. A strategy change is detected by changes outside policy.py, which is a heuristic for the standard module layout. For custom genomes the meta gate measures the whole learner, not an isolated rewriter intervention.

## Run

    docker pull python:3.13-slim
    python -m mindevolution.openended init --seed 17 --population 3
    python -m mindevolution.openended run --rounds 6
    python -m mindevolution.openended status
    python -m mindevolution.openended history
    python -m mindevolution.openended export > learner.json
    python -m mindevolution.openended rollback

Use --db before the command to select an independent checkpoint database. Repeated run commands continue from the current generation. Each command runs at most 20 generations; no hidden background service is installed. A generation commits atomically only after its evaluations finish. Rollback restores the prior state and preserves historical checkpoints. Runtime image identity is pinned for the campaign. Docker and the host remain trusted; use a disposable VM for hostile code.

Optional initialization flags: --budget 32..10000, --population 2..8, --proposals 1..4, --meta-tasks 1..6, --archive-capacity 1..48, --bundle path/to/genome.json. The initial default population has up to three distinct strategies and can expand to the configured capacity through selection. The configured source search budget is an advisory input to custom rewriters, not a count of their actual instructions. The outer runner enforces hard runtime/resource limits.

## Evidence interpretation

Task-local competition ranks holdout and training accuracy; it is not the global learner's strict paired non-regression rule. Audit examples are not used in that competition, but can affect future curriculum and archive retention. Meta tasks use a separate seed namespace, and final fresh audit tasks use another. Task identifiers encode generator seeds and are retained only in the host evidence ledger; mutable rewriters receive an opaque task label rather than a seed-bearing task name. These are reproducible procedural splits, not secret or independent real-world benchmarks. Repeated experiments can still overfit the generator. More complex worlds, larger program domains, stochastic policies, general-purpose reasoning and indefinite improvement are not established.

The default learner is deliberately small. A meta promotion may be rejected or never occur. Retaining the incumbent is a valid result, not a test failure. Report real learning gains and failed candidates, not an assumption of monotonic intelligence growth.

## Qualification

    python -m unittest discover -s tests -v
    MINDEVOLUTION_OPENENDED_DOCKER_TESTS=1 python -m unittest discover -s tests -p test_openended.py -v

The container integration tests exercise true candidate execution and a controlled paired meta-learning comparison. Controlled fixture success is not a demonstration of emergent meta-improvement by the default learner. The campaign benchmark records the default learner's actual behavior across generated tasks.
