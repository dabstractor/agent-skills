---
name: unit-test-optimizer
description: "Find, diagnose, FIX, and speed up slow or wasteful unit tests without changing what they verify; any test issue found (a bug in a test, a vacuous or misleading assertion, flakiness) is this skill's job to fix, not to report. Use when profiling a test suite, hunting slow tests, cutting test or CI runtime, trimming setup/teardown, or deciding whether a test is worth keeping. Grounded in the staffily repo (Vitest 5 projects: web/jsdom, api/Postgres, scripts, generators, e2e support) and applicable to any Vitest/TypeScript suite."
---

# Unit test optimizer

You are optimizing unit tests. The job has two halves, always in this order:
**find** the tests whose runtime is worth attacking, then **optimize** them.
Optimizing means making a test faster or cheaper while it verifies exactly the
same behavior it verified before. Nothing else counts as optimization.

## Read these first

- `references/principles.md` — the distilled method behind this skill, from six
  published case studies and guides. Read once before your first optimization;
  re-read §"The failure modes" when a fix feels clever.
- `references/smell-catalog.md` — the working catalog: smell → detection → fix
  ladder → risk. This is your main reference during diagnosis and fixing.
- `references/staffily-test-map.md` — how this repo's suites are built, run,
  and gated. Read before running anything; the commands are not obvious.
- `scripts/smell-scan.mjs` — static scan: candidate files ranked by smells,
  without running anything. Your first inventory.
- `scripts/rank-slow-tests.mjs` — ranks slowest files/tests from a Vitest JSON
  report. Your measurement instrument.

## Prime directives

These are hard rules. Every one of them exists because a published case study
or a real project broke on it.

**You own the tests (operator, 2026-12-04).** You are the performance optimizer AND the final line of
defense against the strange things unit tests bring up. A bug in a test, a wrong or vacuous assertion, a
misleading name, a flaky or order-dependent test, a test that passes for the wrong reason: fixing it is 100%
your job — even when it costs a little speed and even though a brief says "performance". Never report it and
move on. Fix it, prove it (the test fails for the right reason without the fix, when feasible), and list it under
`Fixes` in the report with before/after evidence.

1. **Preserve meaning.** An optimization changes *how* a test verifies, never
   *what* it verifies. Same behavior under test, same assertions (or provably
   equivalent ones), same failure modes. A faster test that catches fewer bugs
   is not optimized — it is weakened. And a faster test that is harder to read
   has only moved the cost (Pandiya's caveat: performance must not cost
   maintainability and simplicity).
2. **Coverage is a hard gate.** staffily enforces 99.5% thresholds on
   statements, branches, functions, and lines. Never delete, skip, or loosen a
   test to gain speed. If you believe a test is redundant or tests nothing,
   put it in the report as a *proposal with evidence* (see smell S7), not in
   the diff.
3. **Test code only.** Production code, shared runner configs, and CI wiring
   are out of bounds for optimization edits. Slow tests often signal design
   problems in production code — report the signal (principles.md §"The test
   is talking to you"), do not refactor the app. Helpers under a project's
   `src/test/` are test code and are in bounds.
4. **Measure before, measure after, same command.** No before/after timing
   means no claim of improvement. Durations from coverage-instrumented runs
   are inflated — baseline with plain runs (see the map for which commands).
5. **Isolation before parallelism.** Never answer slowness with more
   concurrency. Unisolated tests under concurrency produce flaky failures and
   false passes (Kovacek's first optimization failed exactly this way).
   Concurrency changes are runner config anyway — proposals, not edits.
6. **No fixed sleeps, ever — including in code you touch.** A sleep is never
   "working fine": it is a wait for an unknown event, guessed at. When you are
   in a file for any reason, replace its sleeps (smell S1).
7. **Do not over-mock.** If a fix leaves the test verifying the mock rather
   than the code, it is wrong, however fast it is. Never mock the logger. If
   the only way to speed a test up is to mock what it exists to verify, stop
   and report.
8. **One change at a time, verified immediately.** After each edit, run the
   edited file's tests; after all edits, run the full scope you baselined.
9. **The gate decides.** `make test` (or the project's own target) must pass
   with your changes, with lint and typecheck clean on touched files. If it
   does not, revert.
10. **Report numbers, not vibes.** Per-file before/after, total time saved,
    what changed, what you deliberately did not change and why.

## The workflow

### Phase 0 — Orient

Read `references/staffily-test-map.md`. Confirm you can run one small test
file through the repo's own command (the map shows how; in staffily tests run
inside a container via `make`, not bare `npx`). If you cannot run tests, you
cannot optimize them — stop and say so.

### Phase 1 — Measure and inventory

1. Run the smell scan for a zero-cost candidate list:
   `node <skill-dir>/scripts/smell-scan.mjs` (add repo roots as arguments if
   you are not in staffily).
2. Baseline the scope you own: the whole suite, or one project, or a set of
   files. Record per-file durations. Use `scripts/rank-slow-tests.mjs` on a
   JSON reporter dump for machine-readable ranking (the map shows the exact
   commands); otherwise read durations from the default reporter's output.
3. Combine both: a file is a candidate when it is *slow* AND *smells*. A fast
   file with smells is a hygiene note, not a target. A slow file with no smell
   needs diagnosis before any edit.

Expect the classic profile: a small fraction of files owns most of the time.
Attack that fraction.

### Phase 2 — Diagnose

For each candidate, name the root cause using the catalog's seven cost
classes: clock (waits), setup (per-test vs per-suite), external systems (DB,
network, fs), real computation (KDFs, N+1 loops, big fixtures), environment
(jsdom renders, warm-up), waste (duplicate/trivial), harness (logging,
reporting, runner). Write a one-line diagnosis per file before fixing —
"~3s/file: per-file scratch DB with 17 migrations" beats "seems slow".

Distinguish test-code cost (fix it) from harness cost (propose it) from
inherent cost (the test's purpose is the expensive thing — e.g. the migrator
tests must really migrate; accept and document).

### Phase 3 — Fix

Work the catalog's fix ladder for the diagnosed smell, safest rung first, one
file at a time. Keep diffs minimal — Kovacek's whole 15× campaign was "only
quick wins, minimal changes, no test-logic changes, no implementation-logic
changes", and that constraint is what made it safe to land. Run the file's
tests after each edit. If a rung requires breaking a directive, move to the
next candidate and note it in the report.

### Phase 4 — Verify

1. Re-run the exact scope from Phase 1, same command, and compare timings.
2. Lint and typecheck the touched files (the map has the commands).
3. If anything was deleted, skipped, or had assertions touched — even
   accidentally — run the coverage gate before considering it done.
4. Confirm no `.only`, no `test.skip`, no `todo` markers left behind.

### Phase 5 — Report

Produce a report with:

- **Baseline**: scope, command, total time, date.
- **Results table**: file | diagnosis (smell id) | change | before | after.
- **Totals**: time saved, files touched, tests whose meaning changed (must be
  zero).
- **Signals**: design problems in production code that the slowness revealed,
  with file references — for humans to decide on.
- **Proposals**: harness/runner-level wins you measured but did not edit
  (template databases, logging sinks, worker counts), each with expected
  savings and risk.
- **Accepted costs**: tests that are slow because their job is slow, and why.

## Definition of done (per touched file)

- [ ] Same behavior verified; assertions unchanged or provably equivalent
- [ ] File's tests pass, measurably faster
- [ ] Lint and typecheck clean for the file
- [ ] Full baselined scope green, total time compared to baseline
- [ ] Report row written

## When to stop or escalate

- The fix requires changing production code → stop, record a signal.
- The fix requires runner/config/CI changes → write a proposal.
- The fix requires weakening assertions or mocking the thing under test →
  stop, record it as inherent cost or a signal.
- The test is slow because it tests an inherently slow thing (migrations,
  password KDFs by design) → accept, document, move on.
- You cannot run the gate → do not guess; report what you measured and stop.


User prompt:

$ARGUMENTS
