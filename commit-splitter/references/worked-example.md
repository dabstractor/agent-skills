# Worked example: one integration, 419 files, 12 commits

A reporting feature branch had its entire integration staged at once:
419 paths, +104k lines — migration, engine, GraphQL surface, seeding, a web
widget library, three pages, e2e specs, plus unrelated hygiene and a layout
fix that had landed in the same staging area. The ask: 2–12 commits by
concept, hunk staging where it helps, hooks skipped until the last commit,
no merge. A second agent was editing the working tree at the same time.

## Survey

- `git diff --cached --stat | tail -1` → 419 files; `git status --short` →
  all `A` (new) or `M` (modified). 84 modified files, 3.2k insertions — the
  only place concepts could overlap.
- Full diffs of the small modified files; hunk headers only for the large
  ones (`typeDefs.ts` 4 hunks, `seed.test.ts` 12, `main.test.ts` 3 — each
  one concept, so no split needed).
- `git grep --cached` for who consumes what: `atsLive()` was called only by
  the metrics catalog (so the flag goes with the data model, before the
  engine); `isPublicId` by the engine and the resolver (engine); the web
  widgets imported `pages/Reports/displaySettings` and `reportStyles`, which
  imported `ReportTile/styles` — a cycle, so widgets and pages were split for
  review anyway, with the caveat stated.
- `git log --format='%s' -14` → `type(scope): imperative` with a why-body;
  "Split from <sha> … imports only what the trunk provides" was the house
  style for split commits.

## Plan (bottom-up)

| # | Scope | Content | Hunk splits |
|---|---|---|---|
| 1 | chore | ignore files, vitest `maxWorkers`, static-checks test | README hunks 1 (intro) + 4 (99.5% line) |
| 2 | feat(web) | layout `scroll: page\|panes` model, header heading slot | `RoleDashboard/index.tsx` `scroll="panes"` hunk only |
| 3 | test(web) | coverage backfill for pre-existing components | the RoleDashboard test files from #2's folder |
| 4 | fix(api) | `mapDbError` input errors → BAD_USER_INPUT; DateTime scalar | `resolvers/index.ts` hunks 1, 3, 4 (DateTime only) |
| 5 | feat(api) | migration 0037, entities, enums, permissions, `ATS_LIVE` flag | — |
| 6 | feat(api) | `reporting/**` engine + `scopedRepo.isPublicId` | — |
| 7 | feat(api) | GraphQL surface, loaders, context, test helpers, resolver tests | README hunks 2, 3; `resolvers/index.ts` rest |
| 8 | feat(api) | seed templates, boot rollout, seeder | — |
| 9 | build | `@mui/x-charts`, lockfile, generated types, report operations | — |
| 10 | feat(web) | display settings, style tokens, widget library (97 files) | — |
| 11 | feat(web) | Reports pages, nav, routes, personas, coverage exemptions (150) | — |
| 12 | test(e2e) | Playwright specs, authoring loop, bootstrap harness | — |

Why this order: every group imports only what trunk and earlier groups
provide (#4's scalar is used by #7's resolvers; #5's flag is read by #6's
catalog at load). Tests sit with the code they test. The two grab-bag
commits (#1 hygiene, #3 coverage backfill) keep unrelated changes out of the
feature commits.

## Dry-run, then commit

`split_staged.py run spec.json --dry-run` printed the partition (6, 14, 7, 7,
17, 57, 26, 14, 7, 97, 150, 19 files — the two partial files counted twice),
confirmed every hunk index existed and that the scratch index reproduced the
staged tree. `run spec.json` committed in order with `--no-verify` on 1–11,
aborted if HEAD moved, and ended with `final tree == staged tree`.

Verified afterwards: README hunks 1 and 4 in #1 and 2 and 3 in #7;
`resolvers/index.ts` DateTime hunks in #4 and the resolver spreads in #7;
`git status` clean against HEAD while the other agent's working-tree edits
stayed untouched.

## Lessons

- Diff the modified files, not the new ones — that's the only place concepts
  mix. Hunk headers tell you in seconds whether a big file is one concept.
- Grep the index for consumers before assigning a shared utility to a group.
- State the coupling when you split circular layers; reviewers prefer two
  readable commits with a caveat over one 60k-line commit.
- The first version of the executor took hunks from `git diff HEAD -- path`,
  which reads the *working tree*. It was right by luck (the tree matched the
  index); the tree-equality check proved it. The script now diffs the index
  against the staged tree (`git diff -R --cached <tree> -- path`) and never
  looks at the working tree at all.
