# The staffily test map

How this repo's tests are built, run, and gated. Verify details against the
repo when you start — this map is a snapshot, and the configs' own comments
are the living documentation (they are unusually good; read them).

## The five Vitest projects

Root `vitest.config.ts` merges all five; each also runs alone with its own
config and the same rules.

| Project | Config | Environment | Contents | Notes |
|---|---|---|---|---|
| `scripts` | `vitest.scripts.config.ts` | node | `scripts/**/*.test.ts` | tooling tests; no DB |
| `web` | `web/vitest.config.ts` | jsdom | `web/src/**`, `web/*.test.ts` | full-Providers render harness; `testTimeout: 20_000` (first-mount warm-up budget); `fsModuleCache: true` |
| `generators` | `web/vitest.internals.config.ts` | node | `web/internals/**/*.test.ts` | code generators |
| `api` | `api/vitest.config.mts` | node + real Postgres | `api/src/**/*.test.ts` | global setup makes a per-run DB, migrates it, drops it after; per-file scratch DBs for tests that migrate/commit |
| `e2e` | `e2e/vitest.config.ts` | node | `e2e/support/**/*.test.ts` | the *workings* of the e2e tests; the browser tests themselves are Playwright (`npm run test:e2e`) — out of scope for unit-test optimization |

Test files: ~193 in web, ~175 in api, ~27 in scripts, ~11 in e2e support.
Naming convention: `*.integration.test.ts` marks tests that exercise the real
stack (DB); plain `*.test.ts` is supposed to be unit-scoped. Respect the
distinction — it is the repo's own answer to "what is a unit test here".

## How to run anything (important)

Everything runs inside a container via `make` (Docker + compose, the `tools`
service). The gate (`scripts/gate.ts`) starts the tests' Postgres and exports
`TEST_DATABASE_URL`. Bare `npx vitest` on the host will not have the database
and may not have the toolchain — use make:

- `make test` — every test, with coverage (the gate). Slow; the *verifier*.
- `make test file=api/src/foo.test.ts` — one file, with coverage.
  Extra args ride along: `make test file=api/src/foo.test.ts args='--reporter=json --outputFile=/tmp/r.json'`
- `make test-api` / `make test-web` / `make test-scripts` — one project,
  plain run (no coverage) → these are your *measurement* commands.
- `make test file=… watch=1` — watch mode while iterating on one file.
- `make check` — the whole gate exactly as CI runs it (format, lint, docker
  lint, typecheck, coverage, generators, e2e). The final arbiter.
- Lint/typecheck alone: `npm run lint`, `npm run typecheck` (also container-
  wrapped via make: `make lint`, `make typecheck` — check the Makefile).

`allowOnly: false` in every project: a committed `.only` fails the run.
Coverage thresholds are **99.5** on statements/branches/functions/lines, and
untested files count as 0% (the `include` lists make them visible).

## Measurement recipes

Plain-run timing (use these for baselines; coverage instrumentation inflates
durations and must not be your baseline):

```
make test-api                                   # durations per file in output
make test file=api/src/foo.test.ts args='--reporter=verbose'   # per-test durations
make test file=api/src/foo.test.ts args='--reporter=json --outputFile=/tmp/r.json'
node <skill-dir>/scripts/rank-slow-tests.mjs /tmp/r.json       # ranked, machine-readable
```

For a whole-project JSON ranking, run that project's plain target and the
default reporter's per-file durations, or produce JSON via the project's own
config with the gate's env (`TEST_DATABASE_URL` for api). Prefer scoping
measurement to the project you're optimizing: a root merged run shares the
machine across projects (the web config comment warns its page-mount budgets
starve next to api's DB-heavy files), so root-run numbers are noisy for
per-file attribution.

Static candidates, zero cost, before any run:

```
node <skill-dir>/scripts/smell-scan.mjs          # scans the five project roots
node <skill-dir>/scripts/smell-scan.mjs --json   # machine-readable
```

## Conventions and invariants you must not break

- **`useTransaction()`** (`api/src/test/database.ts`, 18+ files): every test
  in a file gets one transaction on the shared, migrated DB, rolled back
  after; one DataSource per file (`TEST_SETTINGS`: poolSize 1, 10s statement
  timeout). Connects as the API's role (deliberate: a grant migrations forgot
  fails in tests, not in prod). Its per-test transaction **is** the isolation
  contract — do not amortize it (catalog S2).
- **`useScratchDatabase()`** (`api/src/test/scratch-database.ts`, 28+ files):
  per-file empty DB (random `staffily_test_<hex>` name, created/dropped,
  drop-refuses-other-names by regex, 60s drop timeout for the migration
  objects). For files that migrate or commit. The per-file *migrations* are
  the measured cost — see the template-database proposal (catalog S3/S8).
- **Console capture** (web `src/test/console.ts`): console.error/warn are
  captured per test and a test *fails* if it leaves a line unclaimed — React
  and MUI report real bugs that way. Never silence or broaden this to gain
  speed; it is a correctness oracle. The buffer must keep being cleared per
  test (that clearing is also what keeps it cheap — the Kovacek lesson).
- **DebugTrail flushes** (api `src/test/setup.ts`): a test that leaves a
  flush unclaimed fails. Same rule: oracle, not overhead.
- **pino is silenced** in api setup (`pino({ enabled: false })` as the
  fallback log). If a test reads log lines it opens its own captured context.
  Keep new tests on that pattern — do not introduce capturing sinks that
  accumulate across the run (progressive-slowdown symptom, catalog S8).
- **Web render harness** (`web/src/utils/test.tsx`): `render()` wraps
  everything the app gives a component (store, theme, i18n, Apollo
  MockLink from `mocks:`, router at `route:`). MockLink answers operations
  *in the order asked* — a mocked-operation mismatch fails the test. msw
  (`web/src/test/server.ts`) is the escape hatch for non-GraphQL network:
  no request leaves the process.
- **i18n/translations**: pages assert against their translations JSON; keep
  that (asserting data, not literals, is the repo's style — Codit would
  approve).

## The repo's own performance consciousness (already done — build on it, don't redo it)

- `fsModuleCache: true` (web) — was ~190s of re-transform per root run.
- `testTimeout: 20_000` (web) — a deliberate budget so warm-up doesn't kill
  tests sharing the machine; the *tests'* own budgets (some use 4s) stay in
  charge of real hangs.
- Per-run shared DB + real migrator in global setup; per-file scratch DBs
  only where semantics demand (migrate/commit tests).
- In-memory Postgres data dir for the tests' server (a killed run leaves
  nothing behind).
- Per-project make targets (the c2 "run the package you touched" pattern).
- `allowOnly: false` everywhere; `slowTestThreshold` is vitest's default
  (300ms) — slow files are visible in default output.

## Inventory snapshot (from a quick scan — re-measure, don't trust blindly)

- 28 api files import `useScratchDatabase` (per-file DB + migrations).
- 18 api files use `useTransaction` (transaction-per-test — the good
  pattern).
- 17 test files contain `setTimeout`/sleep-style waits; 13 files already use
  fake timers.
- 49 files use `vi.mock` somewhere (check each is a boundary mock, not a
  self-referential one — catalog S7/directive 7).
- 161 files use `beforeEach`; 81 use `beforeAll` (the amortization frontier —
  apply the mutation test before converting).
- The heaviest web mounts are the page/route tests (App, dashboard — the
  config comment names the dashboard featured-strip file's 4s warm-up).
- The seeder tests (`api/src/seeder/*.test.ts`, `seed-employer.integration`)
  are DB-heavy by nature — check for per-test re-seeding that could batch
  (catalog S3 rung 3) before anything cleverer.

## What "the gate passes" means here

`make test` green with your diff = tests pass, coverage ≥ 99.5 everywhere,
no `.only`, no unclaimed console lines or DebugTrail flushes. If you touched
web or api source or configs, `make check` is the real bar (adds lint,
typecheck, format, generators, e2e). Your optimization pass should end with
the narrowest gate that covers your change: `make test` minimum; `make check`
if you touched anything the wider gate sees.
