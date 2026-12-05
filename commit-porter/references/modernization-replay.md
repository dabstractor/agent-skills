# Modernization replay — porting onto a rebuilt foundation

Read this when the working branch is not "the project restructured" but "the
platform was replaced underneath the project": upstream boilerplate got a new
stack (server framework, DB layer, build gate) and the app is replaying its
feature commits on top, in order. Everything in SKILL.md and
`heuristics.md` still applies; this adds what that scenario specifically does
to the port. Calibrated on the Sellario Express→Fastify replay.

## The foundation knows the future

A rebuilt foundation is not built from your merge-base. It was written by
someone who could see the whole queue — including commits AFTER the one you
are picking — and it quietly absorbs pieces of that future in its own idiom:
schema fields baked into a foundation migration, a nullable column expressed
as a later `ALTER` where the incoming commit edits the birth DDL, a central
error mapper where the incoming commit wraps call sites one by one.

Two consequences, both silent:

- A clean apply can **duplicate** work the foundation already expressed.
  Net behavior identical, but the tree now carries the same change twice.
- A conflict count **under-reports** the real overlap, because git can only
  see line adjacency, not intent.

When both sides already did it: skip the incoming edit, record it as
Already-present, and name where the foundation expresses it. Redundant
fidelity is still redundancy.

**The checkout trap.** Restoring a file's post-state wholesale
(`git show <sha>:<path> > <path>`) is ONLY valid for zero-drift files. One
misfiled drifted file silently deletes the foundation's back-ported columns —
and the failure surfaces in a FOUNDATION test you never touched, asserting
real persistence of a field the source timeline only ever round-tripped as an
in-memory echo (repo.save returning the passed object's extra props). That
symptom — a foundation test failing on a field outside your change — means
you clobbered foundation work. Recovery is cheap: the merge-tree dry-run tree
already holds the correct 3-way merge of every file; extract from it
(`git show <dry-run-tree>:<path> > <path>`).

**Zero-drift ≠ self-contained.** A zero-drift TEST file's post-state can
assert post-state BEHAVIOR of files not yet ported (resolvers, seed). Run the
touched tests before committing each batch; reds with forward dependencies
defer to the step that owns the dependency — record them in the plan.

## Measure three ways — the drift protocol

Before touching anything, measure every file the commit touches:

1. **Drift** — `git diff <base> -- <file>` against the worktree. Zero
   drift: the foundation carried the file byte-identical; hunks apply
   mechanically. Large drift: the foundation rewrote it; port by hand.
2. **Payload** — the commit's own diff. What observable thing changes.
3. **Post-state** — `git show <sha>:<file>` diffed against the worktree.
   This is the measurement everyone skips, and it is the only one that
   detects pre-absorbed work at scale: if the post-state already matches,
   the commit is done here regardless of what its hunks look like.

The drift histogram also calibrates fear: a "rug-pull" is rarely total. The
rewrite touches the perimeter (server plumbing, context, data-source,
config); the domain core (entities, enums, permission tables, resolvers)
often crosses byte-identical. Measure before dreading — the histogram tells
you where the port's effort actually lives.

## Merge commits: port the first-parent diff

A queue built from merge commits (`merge feature/X` on main) must be ported
as `git diff <sha>^..<sha>` — what main gained. The combined diff shown by
`git show <merge>` omits files that match either parent and lies about the
change's shape.

## Registry-bound artifacts: migrations are the canonical case

Migrations live in a numbered, ordered directory with a generated registry
(`migration-list.ts`) that a test holds in lockstep with the folder, plus a
scaffold command (`make migration` / `node scripts/cli.ts new-migration`).

- **Git's relocation suggestion can be a collision.** When the old
  `migrations/0013_x.ts` lands "perhaps in `db/migrations/0013_y.ts`",
  check whether that number is already OCCUPIED by the foundation's own
  (unrelated) migration. Renumber past the foundation's last number, in
  dependency order, and write the old→new mapping into the plan. Never let
  a suggested path overwrite a live file.
- **Scaffold with the destination's generator, fill with the source's SQL.**
  The generator owns the numbering, the class-name convention (`Name` +
  13-digit number), and regenerates the registry; hand-editing the registry
  risks format drift the lockstep test will reject. Generate N stubs in
  order, then overwrite each body.

## Doctrine tests read the file as text

Modernized foundations often gate their conventions on SOURCE TEXT, not
behavior: forbidden strings (`IF NOT EXISTS` — "would hide a schema that
has drifted"), forbidden words in down()s (`CASCADE`), required headers
(`/** Why: … */`, first line matching, at most N lines, directly above the
class). Porting verbatim fails a gate that never runs the code.

- **Comments count.** The word "CASCADE" inside an explanatory comment in
  the down() section fails the same regex the SQL would. Rewrite the
  comment, not just the statement.
- The transform, per file: rename class and `name` field to the file's
  derived convention, renumber header comments, strip every guard, re-issue
  plain statements, add the Why header, make down() drop only what it names.

## Idempotency guards are debt concealment

The source's migrations bristle with `IF NOT EXISTS`, `DO $$ … EXCEPTION
WHEN duplicate_object`, and conditional SET NOT NULL because the source
timeline re-ran against drifted databases. The destination doctrine forbids
them: fail loudly. Stripping the guards is not cosmetic — it surfaces the
bugs they were masking:

- Unqualified `DROP INDEX "ix_x"` resolves through `search_path` (public)
  while the index lives in a named schema: the guarded version silently
  no-op'd forever. Schema-qualify every DROP.
- A down() that relied on a sibling migration's table drops to remove its
  own indexes. The foundation cycles each migration up→down→up
  **individually**; each artifact must revert its own work, not assume the
  sequence. That cycle is a stricter contract than "the sequence runs
  forward".
- `CREATE EXTENSION` installs functions into `public` that the schema
  catalog sees; leaving it installed in down() breaks the
  exactly-as-before snapshot diff. Down takes the extension back out; the
  bare `DROP EXTENSION` refusing when something still depends on it is the
  safety working as designed.
- An enum `ADD VALUE` whose down() is necessarily a no-op (Postgres cannot
  drop one value) needs its up() tolerant of the value already existing on
  the re-up — wrap in the duplicate_object exception handler, which is a
  runtime guard, not a forbidden string.

When the destination forbids guards, budget time to find and fix what the
guards were hiding. That is the debt the modernization is collecting.

One guard class is NOT drift-hiding: data-conditional statements on
POPULATED databases. The destination's test databases can persist and be
seeded BEFORE new migrations apply, so a bare `SET NOT NULL` on a newly added
column aborts mid-migration against real rows. Express the conditional
without the forbidden string — `PERFORM 1 FROM t WHERE col IS NULL LIMIT 1;
IF NOT FOUND THEN … END IF;` inside a `DO $$` block — and say in the comment
which population it tolerates. Distinguish the two kinds out loud: guards
that hide SCHEMA drift (strip them) vs. guards that tolerate DATA (port
them, reworded).

## Centralized cross-cutting concerns

Foundations centralize what the source did per-call-site: error mapping
(per-callsite `withFriendlyUniqueError` → central `map-db-error.ts` with a
test-enforced message catalog), auth context, logging. Resolving those
conflicts by keeping the old helper resurrects the deleted idiom. Instead:

- Strip the per-call-site wrappers at every conflicted call site.
- Feed the central registry: new unique indexes/constraints the port adds
  need catalog entries — the catalog's own test names exactly which are
  missing, so run it and obey the list.

## Twin registries port together

A validated-config layer is usually two files held equal by a test: the
zod/env schema and the `.env.example`. Adding a key to one side alone fails
the exactness gate ("example lists exactly the keys the schema reads").
Port both in the same pick: optional keys (empty = off, graceful
degradation) for features that must run keyless in dev/CI.

## Generated artifacts: run the generator

When the destination generates an artifact from sources and a test holds
them in sync (`schema.graphql` printed from the built schema; the frontend's
gql.tada env typed from that file), the port is not done when the source
file is edited — it is done when `make schema` (and whatever drinks
downstream) has rewritten the generated files. A hand-edited generated file
fails the sync test; an un-regenerated one fails it too.

## Append-only security surfaces

Grant/permission migrations enumerate what existed when they ran, plus
default privileges for later tables *in those schemas*. A ported migration
that creates a NEW schema gets no coverage from either. Append a new grants
migration in the destination's guarded idiom (`to_regnamespace` checks) for
the new schema; do not edit the foundation's enumeration.

## Run gates the repo's way, scoped

The modernized foundation runs its tests through a gate (`docker compose
run --rm tools npm run test -w api -- <path>`) because the harness needs the
gate's environment (scratch-database URLs, services). Bare `npx vitest` dies
in global setup. Scoped to the touched directory the gate takes seconds —
run it after every artifact you transform, not once at the end.

Pre-existing failures will be there (the replay is mid-flight). Attribute
before fixing: intersect the typecheck/test error files with the set YOU
touched. Empty intersection means the failure belongs to a later step of
the plan — record it, don't chase it inside this pick.

## Write the plan outside the repo

A monster-commit port plan (the drift measurements, the old→new mapping,
the ordered steps, the gotchas found) goes OUTSIDE the repository — one
directory above the worktree: it survives worktree churn and branch
switches, and it can never be committed by accident. Mark steps done as
they land; the gotchas section is for the next stop in the queue.
