# Three-hour experiment

Runs nine repaired snapshots for 10,800 seconds each, in parallel, using the existing isolation for executable candidates. No source changes are promoted or used as rewrite parents.

- Original: reuse recent numerical hypotheses, versus a fresh population with identical training budget and seed. Increase target coefficient range across three time phases.
- V1: native immutable expression library, with a paired fresh search at the same per-arm budget. Train and holdout are used for library admission; external audit remains independent. Coefficient range increases over three phases.
- V8: keep validated typed programs per task family and compare their reuse with cold synthesis on the same examples. Current train and holdout select between prior expressions and a fresh synthesis; audit and shifted inputs remain untouched until evaluation. This tests program reuse, not changes to the synthesis algorithm.
- V2–V4: fresh finite isolated source proposal, learning and world-invention evaluations, respectively. Fixed candidate parents and runner protections remain unchanged. Candidate failures are reported; failed external V2 audits contribute zero correct answers and explicit invalid counts.
- V5–V7: repeated supplied reference/architecture qualification, not evidence of discovery or autonomous learning.

Every edition runs to a time deadline rather than a fixed replica count. Candidate/runner failures are logged separately; 20 consecutive runner failures fail the job rather than silently spinning. A run with unexpected exceptions or incomplete evidence is not certified. Evidence contains exact data programs, source proposal artifacts where supported by the existing pilot, per-task scores, cold comparisons, and phase/seed traces. No results are committed automatically. Workflow integrity green is not evidence of algorithmic improvement.

The earlier one-hour branch and all repaired snapshots remain untouched.
