# Smell catalog: detect → diagnose → fix

Seven cost classes: **clock** (waiting), **setup** (paying per test what
should be paid once), **external** (reaching outside the process), **compute**
(real expensive work), **environment** (render/host cost), **waste**
(tests that shouldn't exist), **harness** (runner-level overhead — proposals,
not edits).

Each smell has an id used by `scripts/smell-scan.mjs`, a static detection
(grep), a dynamic detection (symptom in a timing run), a fix ladder ordered
safest-first, and a "do not fix" condition. Vitest/TypeScript code is given
for the common rungs; translate for other stacks.

---

## S1 `sleep` — fixed sleeps and real-clock waits · cost class: clock

**Static:** `setTimeout(`, `sleep(`, `await new Promise(r => setTimeout(r…))`,
`waitFor(..., { timeout: N })` with large N; a number ≥ 1000 ms anywhere a
wait is configured.

**Dynamic:** test duration ≈ the sum of its sleep literals, independent of
machine speed; occasional flakiness on slow machines.

**Why it costs:** a sleep waits the *worst case* every run, and still fails
when reality is slower than the guess (Semaphore). It also masks missing
synchronization — the wait exists because nobody knows when the work is done.

**Fix ladder:**
1. Await the real completion signal. In RTL (web): `await screen.findBy...`
   polls the DOM already — delete the sleep, keep the `findBy`.
   In api: await the promise/`vi.waitFor(fn)` which polls until true.
2. If the code under test uses timers (debounce, timeout, retry): fake them.
   ```ts
   vi.useFakeTimers();
   // with React Testing Library, waitFor must advance the fake clock:
   await act(async () => { vi.advanceTimersByTime(500); });
   vi.useRealTimers(); // in afterEach, always
   ```
   Pitfall: fake timers make `waitFor`'s own polling never fire unless the
   clock advances — configure `vi.useFakeTimers({ shouldAdvanceTime: true })`
   or advance inside the wait loop (see staffily's `useDebounce` test for an
   in-repo example of the pattern).
3. Callback/event: pass a completion callback instead of waiting for a clock.
4. Polling with a deadline (only when nothing else exists):
   `vi.waitFor(() => expect(x).toBe(y), { timeout: 3000 })` — this is *not*
   a sleep: it returns as soon as the predicate holds.

**Do not fix when:** the sleep waits on a genuine external resource the test
must use (that's an integration test; flag it as mis-scoped instead — S7).

---

## S2 `per-test-setup` — suite-level work paid per test · cost class: setup

**Static:** `beforeEach` blocks that `await` (DB seeding, server boot, big
fixture construction, fs writes); ≥3 `beforeEach` in one file; a
`beforeEach` whose body is identical in spirit across sibling files.

**Dynamic:** file duration ≈ tests × per-test setup cost; time barely drops
when you delete tests from the file.

**Why it costs:** Kovacek's second-biggest win; Semaphore's `before(:all)`;
c2's `oneTimeSetup` — the same fix three times independently. Setup that no
test writes is setup everyone can share.

**Fix ladder:**
1. **Apply the mutation test first:** does any test *write* what another test
   *reads* (rows, files, module state, Date)? If yes, per-test setup is
   correctness, not waste — skip to rung 3.
2. `beforeEach` → `beforeAll` (+ `afterAll` teardown). For pure factories
   (constructing objects, building mocks), move construction to module scope
   or inside `beforeAll` and give each test what it needs via a clone.
   ```ts
   // before: one heavy build per test
   beforeEach(async () => { ctx = await buildHeavyContext(); });
   // after: one build, read-only use
   beforeAll(async () => { ctx = await buildHeavyContext(); });
   ```
3. Keep per-test *isolation* while amortizing *cost*: seed once, and give the
   mutating tests their own transaction/truncate (combine with S3 rung 2);
   or share the expensive parent and clone the cheap mutable part.

**Risk:** shared mutable state couples tests — they pass in sequence and
fail under parallelism or reordering (directive 5's trapdoor). The mutation
test is the guard: only tests that read can share.

**Staffily note:** `useTransaction()` in `api/src/test/database.ts` is
per-test *by design* (each test gets a rolled-back transaction — that is its
isolation contract). Do not "optimize" it into `beforeAll`. Amortize the
*seed*, never the transaction.

---

## S3 `per-test-db-reset` — the database as a per-test fixture · cost class: external

**Static:** `TRUNCATE`, `DELETE FROM` in `beforeEach`/`afterEach`; a fresh
connection per test; per-file `createScratchDatabase`/`CREATE DATABASE`;
migrations run per file.

**Dynamic:** DB-touching files each cost seconds; total time scales with
file count, not test count; api-project wall time dwarfs web/scripts.

**Why it costs:** "The bulk of your unit tests should not depend on a
database" (Semaphore). A DB round-trip costs 3–5 orders of magnitude more
than an in-process call. Kovacek's whole suite was AEM-context heavy for the
same reason: heavyweight per-test scaffolding.

**Fix ladder:**
1. Ask the scoping question first: is this file a unit test that *uses* the
   DB incidentally, or an integration test that *tests* DB behavior? In
   staffily the naming convention answers it (`.integration.test.ts`). A
   plain `*.test.ts` that needs Postgres is a scoping signal — report it,
   don't silently rewrite it into mocks (that changes what it verifies).
2. Transaction rollback instead of truncate/delete (reused seeded rows):
   this is `useTransaction()` — the repo standard. If you find a file doing
   manual truncates, converting it to `useTransaction` is a safe win *if* its
   assertions still hold (same rows visible, same grants).
3. Batch the seeding: one multi-row `INSERT` or one `builder` pass in
   `beforeAll` instead of per-test inserts (Semaphore: 3 inserts → 1).
4. Kill per-test *connections*: one DataSource per file (`beforeAll` …
   `afterAll`), pool size small — the repo's `TEST_SETTINGS` is the model.
5. Per-file empty databases (staffily's `useScratchDatabase()`): the CREATE
   DATABASE is cheap, the *migrations* are the cost (the file-drop timeout is
   60s for a reason: "seventeen migrations' worth of objects"). Fixing that
   is a harness **proposal** (template database): global setup migrates one
   template once, per-file creation becomes
   `CREATE DATABASE "name" TEMPLATE staffily_test_template`. Migrator tests
   (`db/migrate.test.ts` and friends) must keep real migrations — the
   template is only for files that need an *already-migrated* DB.

**In-test query smells (usually production-code signals — report):**
`query-loop` — a `for`/`forEach` wrapping `.query(`/`SELECT` (the N+1
pattern; Semaphore's fix is a JOIN, but that's production code → signal);
`select-star` — `SELECT *` (more I/O, index-negating, fragile to column
changes).

**Do not fix when:** the test's subject *is* persistence semantics — grants,
migrations, transactional behavior. That cost is the point (accepted cost).

---

## S4 `real-network` — unit tests that reach outside the process · cost class: external

**Static:** `fetch(`, `http(s)://` URLs to anything that isn't a mock host;
`supertest`-style real servers; DNS lookups.

**Dynamic:** duration dominated by latency; failures when offline; flaky in
CI (proxy/DNS differences).

**Why it costs:** "Don't call external endpoints in unit tests" (Kovacek).
Network time is 10–1000× compute time and non-deterministic — and Semaphore
adds: it hammers real services when the suite runs often.

**Fix ladder:**
1. staffily's web suite already has the two right doors: Apollo `MockLink`
   (GraphQL answered from `mocks:` in `render()`) and msw
   (`web/src/test/server.ts` — "no request leaves the test process"). Move
   stray `fetch` tests behind one of them. Note MockLink answers *in the
   order asked* — converting a fetch test to MockLink preserves only the
   semantics you keep explicit.
2. Mock at the client/transport boundary, not inside the module under test
   (a `vi.mock` of the module's own API layer can change what the test
   verifies — directive 7).
3. If the test exists to pin a *real* contract → it is a contract test
   (Fowler, per Semaphore): keep it, but tag/report it as out of unit scope.

**Do not fix when:** it's an msw/MockLink test already — those are the fix.

---

## S5 `kdf` — real expensive computation per test · cost class: compute

**Static:** `bcrypt`, `argon2`, `scrypt`, `pbkdf2`, `deriveBits`, large
`createHash` loops, big fixture JSON built per test, `Math.random`-heavy
loops.

**Dynamic:** a handful of tests cost 100× their siblings; CPU pegged (not
IO-bound) during those files.

**Why it costs:** a KDF at production cost is *designed* to take ~100ms+;
paying it per test multiplies into seconds. This is compute that production
pays once per password and tests pay per test.

**Fix ladder:**
1. Check for an existing test-cost seam first (many repos expose a cheap
   hash for tests via env/DI — grep the source for it before inventing one).
2. Compute the expensive artifact **once** (`beforeAll`/module scope) and
   reuse the *result* read-only (class S2).
3. Inject the expensive primitive (Semaphore's inversion-of-control: pass the
   hasher/db-object in) and substitute a cheap real implementation in tests —
   a real fast function, not a mock that asserts on itself.
4. If the module under test *is* the KDF: the cost is the point. Accept and
   document; do not mock the hash function in its own tests.

**Fixture bloat** (same class): giant JSON/object literals rebuilt per test.
Build once at module scope; or split the file so only the tests that need
the big fixture pay for it (c2's per-package split, applied to one file).

---

## S6 `render-repeat` — environment and render cost (web/jsdom) · cost class: environment

**Static:** ≥6 `render(<` in one file; `userEvent` loops; full-page imports
(`App`, route-level components) for assertions about one widget; repeated
identical `mocks:` arrays.

**Dynamic:** the file's first test costs seconds, the rest are fast (that's
warm-up — see *harness*); or every test costs the same large amount (that's
per-test mount cost).

**Why it costs:** jsdom + MUI + lazy routes make each full mount expensive;
staffily's own config comments budget a 4s first-mount warm-up in the
dashboard tests. Mounting the whole world to assert one leaf is the UI-world
version of S2.

**Fix ladder:**
1. Mount the component under test, not the page that contains it (the test
   util's `render` already wraps full `Providers` — that's the fixed part of
   the cost; the variable part is *what* you mount).
2. Reuse read-only mount results *within* RTL hygiene: one mount can serve
   several assertions about the same rendered state; do **not** share a
   mounted tree across tests that mutate (props/state/store) — that is the
   S2 mutation test again, and RTL per-test unmount exists to stop state
   leaks between tests.
3. `userEvent`/`fireEvent` sequences: prefer `fireEvent` for pure DOM
   assertions, `userEvent` when interaction semantics are the subject
   (userEvent is an order of magnitude more work per call).
4. Large `mocks:` arrays repeated per test: extract to a module-scope
   constant (pure data — safe to share; the MockLink itself is per-render).

**Warm-up specifically:** first-mount cost (lazy routes, MUI, i18n) is
*budgeted and known* in this repo (`testTimeout: 20_000`, the config comment
explains why). Making warm-up cheaper (preloading, config changes) is a
harness proposal — measure before proposing.

**Do not fix when:** the test verifies the mounted page's actual composition
(route-level behavior). Splitting it into leaf tests would change what it
verifies.

---

## S7 `waste` — duplicate, trivial, obsolete, mis-scoped tests · cost class: waste

**Static:** identical scenario in two files; tests asserting a getter/setter
pair; tests of the mocking framework itself ("did `when().thenReturn()` return
then?"); `.test.ts` files with DB/network in a project whose unit tests don't
have them; tests of deleted features.

**Dynamic:** mostly invisible to timing — waste is found by reading, not
profiling (one reason the smell scan and the read-through both matter).

**Why it costs:** every wasted test is paid on every run forever (c2: the
project tuned its suite *twice in six months*; waste regrows). But —
**directive 2 — staffily's 99.5% coverage gate makes deletion a gated
action**: removing a test can drop a branch below threshold even when another
test "covers the same thing" (assertions and coverage aren't the same
instrument). And the guides genuinely disagree here: Pandiya would skip edge
cases unlikely in production; IBM mandates boundary and negative testing.
The coverage gate resolves that argument in favor of detection — an edge-case
test you believe is unnecessary is still a proposal, never a deletion.

**Protocol (Semaphore's, hardened for this repo):**
1. Run the file's tests; all pass.
2. Falsifiability check: comment out the *code under test* (locally, never
   committed). Does the test still pass? Then it verified nothing — the
   strongest possible deletion evidence. Revert the code immediately.
3. Redundancy check: find the other test that covers the same behavior —
   cite file and test name in the proposal.
4. Write a **proposal** in the report: file, test, evidence, expected time
   saved, coverage risk. Do not delete in this pass. Mike Corum's variant is
   the model: quarantine suspected duplicates (a naming convention), run
   them periodically, delete only after they never fail alone.
5. Mis-scoped (a "unit" test that is really integration): report it under
   Signals — its existence is information about testability (Codit: "listen
   to what the tests are trying to say").

**Never fix by:** `test.skip`, `todo`, deleted assertions, or loosened
thresholds. `allowOnly: false` and the gate will catch some of this — do not
make them catch you.

---

## S8 `harness` — runner and harness overhead · cost class: harness (proposals, not edits)

Not test-code smells; things you *measure* and *propose*, because they live
in configs and CI (directive 3). Measured evidence required for each.

**Static:** heavy logging libraries in test deps; report instrumentation on
every run; serial runner configs; no module cache.

**Dynamic:** the killer symptom — **each test/file slower than the last
across a run** = accumulation (memory or state; Kovacek found a test-logging
library buffering every trace line in memory — its replacement alone was a
3.3× win). Also: total time far above the sum of per-test times (runner
overhead); coverage runs much slower than plain runs (instrumentation).

**The known harness facts of this repo (already done — do not re-propose):**
- api setup silences pino (`pino({ enabled: false })`) and web setup captures
  console.error/warn into a cleared-per-test buffer — both are the "cheap
  sink" pattern Kovacek's win came from. Verify the clearing stays intact
  (web `consoleLines`, api `flushes`) rather than adding more capture.
- `fsModuleCache: true` on web (a comment in `web/vitest.config.ts` records
  ~190s of re-transform without it).
- vitest runs test *files* in parallel by default across pools; the root
  merged run deliberately shares the machine among projects.
- Per-project targets exist (`make test-api`, `make test-web`, …) — c2's
  per-package split, already built.

**Candidate proposals for this repo (each needs a measurement first):**
- **Template database** for `useScratchDatabase()` files (S3 rung 5) — the
  single biggest measured-cost lever visible in the api project.
- Worker/pool tuning in the root run (Kovacek: more forks is *not* more
  speed; 2 was his optimum, and the web project has per-file budgets that
  starve under over-parallelism — the config comment says so).
- `slowTestThreshold` raised to surface slow files in every default report
  (cheap observability; c2's "list every test's time" made their effort
  efficient).

**Verification for any harness proposal:** baseline plain run → apply on a
branch → same run again → report both numbers, plus flakiness check
(Kovacek's first parallelization *slowed nothing and broke tests*; the
numbers must come from the real gate command, not a bespoke one).
