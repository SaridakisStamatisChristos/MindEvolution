# Python source-rewriting research backend

The existing expression engine is unchanged. This branch adds a second backend with a complete, multi-file Python source genome. The agent may replace, add or delete modules, including its own proposal generator and entry point. No AST operation allowlist, import allowlist or restricted Python grammar is applied.

The host controller, goal evidence, runner and revision ledger are outside the genome. Mutable Python is executed only inside disposable Docker containers, never in the host interpreter. The candidate has no host mounts, Docker socket, host credentials or network. It runs as a non-root user with a read-only container filesystem, a small ephemeral /tmp, dropped capabilities, and process/memory/time/output limits. Docker is not a formal security boundary against kernel or runtime vulnerabilities. Run untrusted genomes on a dedicated disposable machine or VM; the host and Docker daemon are trusted operator infrastructure. Never use a privileged container or mount host secrets. No fallback to host execution exists.

## Start

    docker pull python:3.13-slim
    python -m mindevolution.pyrewrite demo
    python -m mindevolution.pyrewrite status double
    python -m mindevolution.pyrewrite act double 123
    python -m mindevolution.pyrewrite export double > genome.json
    python -m mindevolution.pyrewrite evolve double
    python -m mindevolution.pyrewrite history double
    python -m mindevolution.pyrewrite rollback double

The default seed learns integer-valued functions by synthesizing Python expressions, then rewrites both policy.py and evolver.py. It is a small bootstrap strategy, not a limit on future Python programs. Custom modules may use classes, functions, loops, exceptions, recursion, standard-library imports, data structures and dynamic Python operations within the container runtime.

## Genome interface

A JSON object maps relative Python module paths to UTF-8 source. agent.py must expose:
- solve(inputs: tuple[int, ...]) -> int
- rewrite(context: dict) -> list[dict[str, str]]

rewrite receives the entire current bundle, training examples, training-only score, revision, seed and search budget. It returns up to four full replacement bundles. It can replace itself. It never receives holdout labels or the holdout dataset in the rewrite request. A candidate may see inputs to solve and is evaluated as untrusted code; repeated validation against a fixed holdout can overfit that evidence. Use fresh external suites for scientific claims.

The evaluator checks both splits twice in opposite order, enforces deterministic integer outputs, rejects per-example regressions and requires strict accuracy/error/size improvement. It does not prove general semantic correctness or all-input determinism. A self-rewriter may fail, stall or return no proposal. Source bundles are content addressed and accepted revisions committed atomically with a compare-and-swap parent check. Rollback restores a prior bundle. The operator controls the runtime image, which is recorded by identity.

Register a custom goal and optional complete seed genome:

    python -m mindevolution.pyrewrite register goal.json --bundle genome.json
    python -m mindevolution.pyrewrite propose mygoal candidate.json

Goal format:

    {"name":"mygoal","train":[[[1],2],[[3],6]],"holdout":[[[4],8],[[9],18]]}

An operator-supplied proposal undergoes the same qualification as an autonomous proposal. No LLM is required. The backend does not self-modify the host controller, expand host permissions, or autonomously deploy to other systems.
