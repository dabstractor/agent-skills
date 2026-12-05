---
name: commit-splitter
description: "Split a large staging area or any staged changes into a sequence of concept commits: survey the staged diff, group whole files and individual hunks into 2–12 commits by feature, and commit them in order without touching the working tree. Use when asked to split the staged changes into commits, make a commit plan from the staging area, break a change into logical commits, use hunk staging to separate concepts, or turn one giant integration into reviewable commits — especially when another agent may be editing the working tree at the same time. Triggers — staged, staging area, hunk staging, split commits, commit plan, logical commits, --cached."
---

# Commit Splitter

Turn everything in the index into a sequence of commits that each carry one
concept, hunk by hunk, while the working tree is never read. The model does
the judgment — what the concepts are, how they order, what the messages say.
`scripts/split_staged.py` does the mechanics and refuses to lose anything.

Run scripts relative to this skill directory:
`python3 <skill-dir>/scripts/split_staged.py …`

## Hard rules

1. **Never read or write the working tree.** No `git add`, `git reset`,
   `git restore --staged`, `git commit <path>`, `git stash`, `git checkout --
   <path>`. Another agent may be mid-edit; the index is the only source of
   truth. The script works from a temporary index fed by the staged tree
   (`git write-tree` → `update-index --index-info`; hunks via `git apply
   --cached` from the diff between the previous commit's blob and the staged
   tree's blob).
2. **Nothing is left behind.** Every run ends by proving HEAD's tree equals the
   staged tree. If the script says it doesn't, say so — the index still holds
   everything; nothing is lost.
3. **One concept per commit.** Tests travel with the code they test; a
   feature's docs travel with the feature. Shared files (README, barrel or
   index files, package.json, coverage config) carry several concepts: split
   them by hunk.
4. **Hooks run on the final commit only** (pass `--no-verify` on the rest)
   unless the user says otherwise, so a slow pre-commit gate runs once, not N
   times. `inspect` and `run` print where hooks are configured and whether
   that place exists.
5. **Plan before committing.** Dry-run first; show the plan when the user
   asked for one. Don't merge, push, or rebase — that's the user's call.

## Workflow

1. **Survey**
   - `git status --short` and `git diff --cached --stat | tail -1` for the shape.
   - `git log --format='%s' -15` for the repo's message convention
     (`type(scope): imperative lowercase` with a why-body, or whatever it uses).
   - `python3 scripts/split_staged.py inspect` — every staged path with its
     status and, for modified files, the numbered hunk headers. New files are
     whole; only modified files can carry more than one concept.
2. **Read where concepts overlap.** Diff the *modified* files in full
   (`git diff --cached -- <paths>`), not the new ones; for very large ones read
   hunk headers, then only the hunks that matter. Find the dependency direction
   with `git grep --cached -l "<import>" -- <dir>` so the groups order
   bottom-up: tooling/hygiene → fixes to existing code → data model →
   engine → API surface → seeds → deps/clients → UI primitives → pages → e2e.
   Tightly coupled layers (widgets that import page-level style tokens) may
   still be split for review — tell the user those intermediate commits won't
   typecheck alone.
3. **Plan.** 2–12 groups, each with `paths` / `prefixes` / `exclude` /
   `partial` and a `subject` (+ `body`). Write the spec to a temp file outside
   the repo. `partial` takes hunk indices (1-based, as numbered at that point in
   the sequence) or `"rest"`.
4. **Dry-run.** `python3 scripts/split_staged.py run spec.json --dry-run`.
   It checks the partition (every staged path in exactly one group; partial
   files only where declared; no path both whole and partial; every hunk index
   exists), applies everything in a scratch index and proves it reproduces the
   staged tree.
5. **Commit.** `python3 scripts/split_staged.py run spec.json`. It commits in
   order, aborts if HEAD moves underneath it, and finishes with the
   tree-equality check. Afterwards `git status` shows the index clean; unstaged
   working-tree edits remain unstaged, as they should.
6. **Report.** `git log --oneline <base>..HEAD`, which files were split by
   hunk, and anything the user should know: where hooks live and whether they
   ran, coupled commits, a tree mismatch.

## Spec

```json
{
  "groups": [
    {
      "subject": "feat(api): expose reports over GraphQL",
      "body": "optional body paragraphs",
      "paths":   ["api/schema.graphql"],
      "prefixes": ["api/src/reporting/"],
      "exclude": ["api/src/reporting/ats/"],
      "partial": {"README.md": [1, 4], "api/src/resolvers/index.ts": "rest"}
    }
  ]
}
```

- `prefixes` pulls in every staged path under them; `exclude` hands paths or
  prefixes to a later group.
- `partial` indices are relative to what remains when that group runs: the
  first group to touch a file picks explicit hunks; a later group takes
  `"rest"` (or indices among the remaining hunks). A file is never both whole
  and partial.
- Deletions (`D`) are whole-file: put them in the group that removes the feature.
- `message` may replace `subject` + `body` with the full text.

## Notes

- Paired with **branch-flattener**, which produces the lump this skill splits
  (flatten the feature branch → docs out → rebase → gate → `reset --soft`).
  When the lump came from a squash, cite it in each body in the house style:
  "Split from `<sha>` (full gate: …). Imports only what the trunk and the
  earlier split commits provide."

- The script refuses an empty index and unmerged entries, and never runs hooks
  itself; it only decides when to pass `--no-verify`.
- `--no-verify-all` skips the final commit's hooks too (only when asked).
- See `references/worked-example.md` for a 419-file integration split into 12
  commits with two hunk-level splits and the reasoning behind the grouping.
