# Principles: what six guides agree on

Distilled from six sources on unit test performance, with the sharpest
insights from each. The sources:

- **Kovacek** — Matija Kovacek, *Optimizing slow Unit Tests*: a 343-class,
  1083-method AEM/JUnit/Mockito suite taken from ~15 min to ~1 min.
- **Semaphore** — Tomas Fernandez, *9 Ways To Make Slow Tests Faster*.
- **c2** — the c2.com wiki page *OptimizingUnitTests* (Kent Beck, Don Wells,
  Manfred Lange, Mike Corum and others' experience reports).
- **Codit** — Stijn (Codit), *Optimizing Test Fixtures for Effective Unit
  Testing*.
- **Pandiya** — Dileep Pandiya, *Unit Test Performance Optimization*: a
  language-agnostic checklist of ten techniques (necessity, private methods,
  refactoring, runners, frameworks, mocks, parallelism, subsets, caching,
  measurement), closing with the caveat that performance must never cost
  maintainability and simplicity.
- **IBM** — Powell & Smalley, IBM Think, *11 unit testing best practices*:
  mocks/stubs, extreme use patterns, CI/CD, short-simple-fast tests, naming,
  all eventualities, AAA, test fully and often, restore the environment,
  public interface only, functionality not business rules.

## The method everyone shares

**1. Measure, then attack the slowest.** No guide advocates blind changes.
c2's contributors ranked tests by per-test duration (their runner printed it;
CsUnit listed every test's time; others used profilers) and focused effort
there "thus avoiding a waste of time". Kovacek's biggest single win came from
*investigating* progressive slowdown, not from rewriting tests. Semaphore
gates the whole effort behind a measurement-first framework.
*In this skill:* Phase 1 exists before Phase 3 for this reason. The smell scan
and the timing rank are two instruments; a candidate must show up in both.

**2. Unit tests are self-contained.** Databases, network, external services,
UI — out (Semaphore is most direct: replace external components with test
doubles; Kovacek: never call real endpoints from unit tests, mock their
responses; c2: "very aggressive use of mock objects"; Pandiya: run only what
is necessary). The unit's dependencies are the wall; the doubles are the door.
*In this skill:* smells S3, S4.

**3. But isolation has a failure mode: over-mocking.** The counterweight all
guides add: a test that mocks everything verifies nothing. Kovacek: don't test
that Mockito works, don't overuse mocking, don't test getters and setters.
Codit: over-stubbed tests "only test the test fixture itself, instead of the
service under test" — and **never create a test fixture for a logger**.
Semaphore's mocks trade away drift detection (hence contract tests as the
companion). *In this skill:* directive 7; the fix ladders always prefer
asserting real outputs over adding mocks.

**4. Amortize read-only setup.** The most repeated concrete fix in the set:
Kovacek converted `@BeforeEach` to `@BeforeAll`; Semaphore moved `before(:each)`
to `before(:all)` for non-mutating tests; c2's Mike Corum built `oneTimeSetup`
so an expensive setup ran once for a whole group of test classes; Semaphore
also batches fixture inserts into one statement. Setup that no test mutates
should be paid once. *In this skill:* smell S2 — with the mutation test as the
safety condition.

**5. Test behavior through the public surface; assert data, not internals.**
Pandiya: don't test private methods — they are implementation details that
change. Semaphore's ShoppingCart example: a test reaching into private fields
makes refactoring impossible; test the public interface. Kovacek: test
behaviour, not implementation. Codit's sharpest formulation: move the test
"from method-to-data" — act through the real service, assert on result data,
not on which behind-the-scenes methods were called. *In this skill:* directive
1; this is also why removing assertions is never an optimization.

**6. Remove waste — but prove it's waste first.** c2's Once And Only Once: if
setup is verified in every test, verify it in one. Semaphore's deletion
protocol is the proof mechanism: run the suite, remove the *tested code*, and
if the suite still passes, the test verified nothing (tests should be
falsifiable). Mike Corum quarantined suspected duplicates under a `_DUP_`
naming convention, ran them weekly for months, and deleted only those that
never failed alone. Pandiya: test only what's necessary. *In this skill:*
smell S7 — as proposals with evidence, because coverage gates make silent
deletion dangerous (directive 2).

**7. Parallelize only after isolation.** Semaphore: parallelization "has the
most immediate benefits with the least effort" — once tests are isolated; with
side effects it produces race conditions and flaky failures. Kovacek lived
this: his first optimization (JUnit 5 parallel execution) *failed* — tests
broke on shared context and time didn't even improve; the later,
runner-level `forkCount=2` worked, and bigger values gained nothing and
risked crashing low-resource machines. c2's version: split the suite into
package-scoped targets so you run what's near your change (accepting the risk
of missing cross-package breakage, compensated by periodic full runs).
*In this skill:* directive 5; parallelism belongs to the harness proposals.

**8. Fixed waits are a design smell, not a technique.** Semaphore: a sleep is
"wait for something and didn't know how long" — it slows the suite, hides
flakiness, and breaks on slower machines. Replace with synchronization:
async/await, callbacks, polling with a deadline, timeouts. *In this skill:*
smell S1, directive 6.

**9. Watch the harness, not just the tests.** The most under-appreciated
insight in the set. Kovacek's single biggest win (3.3×) was replacing a test
logging library that accumulated every trace-level line in memory — a test
logging library, not a test. c2's PaulKrause: "extensive reporting can really
slow you down... it often takes longer to time a test and print that
information than it took to run the test." Kovacek's symptom for finding
this: **each test gradually slower than the last** — progressive slowdown
across a run means accumulation (memory or state), not per-test cost.
*In this skill:* cost class *harness*; the catalog's dynamic symptoms include
the progressive-slowdown check.

**10. Time budgets are policy, not preference.** Semaphore: a suite slower
than a coffee break is too slow; a CI pipeline over 10 minutes is not
continuous integration. c2: 10 minutes is "big big trouble" — Kent Beck
personally trimmed C3's 25-minute suite back to one minute; the good projects
in the reports run in seconds-to-minutes. Budgets turn "feels slow" into an
engineering target. *In this skill:* the report's totals section; a budget
tells you when to stop optimizing.

**11. Tests are code and decay without upkeep.** Semaphore: "tests are code
and should be treated with the same care"; a suite slows down gradually
unless maintained. Kovacek: treat tests as implementation code — clean,
quality, performant. c2's projects were tuning their suites *repeatedly*
("the VcapsProject has been through this twice already in 6 months").
Pandiya's closing caveat belongs here too: performance is not the only
criterion — a faster test that is harder to read or maintain has traded one
form of cost for another. *In this skill:* the report is written for the
next round, not just this one; a fix that damages readability is a bad fix.

**12. Slow tests are a design signal.** The deep common thread. Semaphore:
tightly-coupled tests betray tightly-coupled code (their remedy,
branch-by-abstraction, is a production refactor). c2: logic leaking into GUI
classes was a stated cause of slow tests. Codit: fixture overuse means "too
many dependencies, too much scattered functionality, and no real points of
contact" — *listen to what the tests are trying to say, since the bad ones
are often the loudest*. Pandiya: refactor for testability. *In this skill:*
directives 3 and the report's Signals section — the optimizer's job is to
relay this signal, not to act on it.

**12b. Caching and subsets are legitimate levers** (Pandiya's techniques
8–9, IBM's CI framing): run only the tests near your change (suites,
filtering, per-project targets) and reuse what a previous run already
computed (test results, transformed modules). Vitest's `fsModuleCache` is
exactly this, and this repo already turned it on (~190s saved per root
run). The stale-cache caveat: a cache that hides a change is worse than no
cache — verify against a clean run before trusting a suspiciously fast one.

## The one genuine tension in the set

**Edge cases: skip or test?** Pandiya says avoid testing edge cases unlikely
in production (fewer tests, faster). IBM mandates the opposite — study
extreme use patterns, cover all eventualities, positive and negative
(robustness). This is a real performance-vs-detection trade-off, not a
contradiction. **In this repo the tension is already resolved for you:** the
99.5% coverage gate means edge-case branches *must* stay tested — so the
optimizer never resolves it unilaterally. An edge-case test you believe is
unnecessary is a S7 proposal with falsifiability evidence, never a deletion.

**Mocks: more or less?** Four sources say mock aggressively for isolation;
two (Codit, Kovacek) warn that over-mocking tests the fixture. The synthesis:
mock at *boundaries* (network, DB, clock), assert *real data* from the thing
under test. Never mock the logger; never mock the subject.

## The failure modes

What the guides warn against, as a checklist. If your plan matches any line,
stop.

- Deleting or skipping tests to make the suite faster (Semaphore: obsolete
  tests exist — but removal is a *protocol with evidence*, never a shortcut).
- Answering a race with a longer sleep (Semaphore: waiting hides flakiness).
- Mocking the thing under test, or the logger (Codit).
- Testing the fixture: asserting what the mock was called with instead of
  what the code produced (Codit).
- Turning on parallelism to hide shared state (Kovacek, Semaphore).
- Reaching into private state to assert (Semaphore, Pandiya, IBM #10).
- Rewriting test logic while "optimizing" it (Kovacek's ground rule: don't
  change test code logic).
- Leaving the environment dirty (IBM #9: reset globals, close connections,
  delete temp files — stray state trips future tests; this repo's unclaimed-
  console and unflushed-trail checks are that discipline, enforced).
- More workers/forks because some is good (Kovacek: forkCount=2 optimal,
  more crashed low-resource machines).
- Trusting coverage-run timings (instrumentation inflates them; measure
  plain runs).

## Attribution of the headline numbers

When you cite wins, cite them honestly: Kovacek's 13× (15 min → ~1 min)
decomposed as 3× from test-code cleanups, 3.3× from the logging sink, 1.5×
from forkCount=2, and the rest from build tooling (Maven daemon). Most of a
big win usually lives in one or two boring places — which is why Phase 2
(diagnosis) comes before Phase 3 (fixing).
