---
name: branch-flattener
description: "At the end of a feature branch, flatten it to one commit on a matching integration/<name> branch (git reset --soft to the commit the work started from), pull the agent docs out of the index in one go, rebase the single commit onto trunk with one round of conflicts, run the gate, and hand the staged lump to commit-splitter — with a second agent planning the split in parallel from immutable refs while the conflicts are being resolved. Use when asked to flatten or squash a feature branch before rebasing, prepare integration/<feature>, pull the docs out of a branch, or split a branch after rebasing it onto main. Triggers — flatten, squash the branch, integration branch, end of the feature, before the rebase, rebase onto main, docs out, split after rebase, feature/<name>."
---

# Branch Flattener

Close out a feature branch the way this repo does it. Three skills chain:
**branch-flattener** (this one: flatten, docs out, rebase, gate) →
**resolve-merge-conflicts** (the rebase's conflict round) →
**commit-splitter** (re-split the staged lump into logical commits).

## Why this exists

Planning notes and other agent docs are committed on the feature branch as
the work goes — they are never committed on trunk — so the branch is a mess
to rebase and the docs are scattered through its history. One `reset --soft`
to the commit the branch started from puts every change, and every doc, in a
single index: the docs come out in one command, and the one remaining commit
rebases onto trunk with a single round of conflicts instead of one per
commit. The flattened commit is not what lands, though — it is re-split into
logical commits that read as what went into the feature, not as a
chronology. `feature/<name>` is never moved: it is the record of the work.
Everything happens on `integration/<name>`.

## Hard rules

1. **Never move `feature/<name>`.** It is the record. All work is on
   `integration/<name>` (created at the feature tip, then soft-reset).
2. **Clean tree before the flatten.** `reset --soft` keeps the index, so a
   staged-but-uncommitted change would silently join the squash. The script
   refuses a dirty index or tree; commit or stash first.
3. **Docs come out before the squash commit.** Everything trunk's
   `.gitignore` excludes but the branch tracked (force-added), plus anything
   the user names, is `git rm --cached`'d from the one index — they stay on
   disk. The squash and the rebase never carry them; the planner never sees
   them.
4. **One commit until the gate is green.** Fix forward by amending the
   squashed commit, not by adding commits, so the split starts from a single
   known-good tree. Record the gate result for the split messages.
5. **The planner works only from immutable refs.** While the rebase is in
   progress, the worktree's HEAD, index and files are in flux: the second
   agent reads `$base..$squash` and nothing else — never `--cached`, never a
   bare `git diff`/`git status`, never a write.
6. **Hooks are skipped for transient work.** The squash commit is thrown away
   by the split and the rebase's `--continue` would run the pre-commit gate
   on a half-resolved tree; run the gate explicitly afterwards instead.
7. **Don't merge or push.** The user decides when the feature goes in.

## Agent A — flatten, rebase, gate, hand off

1. **Preflight.** `git fetch origin`. Checkout `feature/<name>`; tree clean.
   `python3 scripts/flatten_branch.py --feature feature/<name> --trunk origin/main --dry-run`
   shows the base (`git merge-base`), how many commits and files the squash
   holds, how far trunk has moved, the integration branch's fate, and every
   doc that will come out. Confirm the doc list with the user if it looks
   wrong (empty when docs were committed without an ignore rule → pass
   `--docs`; something listed that must land on trunk → exclude it).
2. **Flatten.** Same command without `--dry-run`. It creates
   `integration/<name>` at the feature tip, `reset --soft`s to the base,
   proves the index equals the branch diff, pulls the docs out, and makes
   the one squash commit (`--no-verify`). Note the squash SHA and the base.
   `--replace-integration` moves an existing `integration/<name>` that is
   not an ancestor of the feature tip (the old tip stays in the reflog).
3. **Announce the hand-off** to the planner now (see below): `$base`,
   `$squash`, `$trunk`. This is the long step; the planner works in
   parallel.
4. **Rebase.** `git -c core.hooksPath=/nonexistent rebase origin/main`
   (hooks off for this command only; nothing is configured). One commit, so
   at most one conflict round. Resolve with the **resolve-merge-conflicts**
   skill: take trunk's structure (renames, moved files, new gates) and
   re-apply the feature's intent on top; never resolve a file by taking a
   side wholesale without reading it. Keep a list of every file you resolved
   — the planner needs it. `git rebase --abort` returns to the squash if it
   goes wrong; `feature/<name>` is untouched either way.
5. **Gate.** Run the project's gate on the rebased squash (lint, typecheck,
   unit with coverage, e2e — whatever `make gate`/CI runs). Red → fix and
   `git commit --amend --no-edit` so it stays one commit. Note the result
   ("full gate: 5506 unit, 53 e2e passed") for the split messages.
6. **Hand off.** Optionally `git tag squash/<name> <sha>` so the "split
   from" citations stay resolvable. Then `git reset --soft origin/main`:
   the index now holds the rebased, gated lump, uncommitted. Tell the
   planner: the final squash SHA, the trunk tip, the gate result, and the
   files you resolved during the rebase. The planner (or you, if alone) then
   runs **commit-splitter** on it.
7. **Report** when the split is done: `integration/<name>` ready on top of
   trunk, `feature/<name>` untouched at its original tip, the conflict
   resolutions, the gate result, the commit list. No merge.

## Agent B — plan the split while A resolves conflicts

Inputs from A: `$base` (merge-base), `$squash` (the flattened commit),
`$trunk` (origin/main). Work from these three refs only:

- Shape: `git diff --stat $base $squash | tail -1`,
  `git diff --name-status $base $squash`.
- Where concepts overlap — modified files, not new ones:
  `git diff --diff-filter=M $base $squash -- <path>`; hunk headers
  (`grep '^@@'`) first for big files. `git show $squash:<path>` to read a
  file as the squash has it; `git grep -n <import> $squash -- <dir>` to
  find who consumes what (the index of A's worktree is off limits).
- Watch list — the files both sides touched, i.e. what A is resolving:
  `comm -12 <(git diff --name-only $base $trunk | sort) <(git diff --name-only $base $squash | sort)`.
  Expect your plan for these to need a second look after the rebase.

Then follow commit-splitter's survey → read → plan steps against
`$base..$squash` instead of the index, and write the spec: 2–12 groups,
bottom-up (hygiene → fixes → data model → engine → API → seeds → clients →
primitives → pages → e2e), tests with the code they test, `partial` for
shared files. Explicit hunk indices are provisional — they are numbered
against `$base`, while the final `inspect` numbers them against trunk's tip —
so prefer `"rest"` for later groups and let the dry-run correct you.

When A reports the gate green and the lump staged: `split_staged.py inspect`
(numbered hunks, now real), adjust the plan for the resolved files,
`run spec.json --dry-run` until the partition is exact, then `run spec.json`
(hooks on the final commit only). In the repo's house style each body cites
the squash and what it imports: "Split from `<sha>` (full gate: …). Imports
only what the trunk and the earlier split commits provide." Finish with the
tree-equality check the script prints and `git log --oneline origin/main..HEAD`.

## If you are alone

Do A's steps 1–6, then B's planning on the staged lump directly (the index is
yours now), then the split. Same rules, same order.
