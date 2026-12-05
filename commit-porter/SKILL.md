---
name: commit-porter
description: Port a queue of commits from one branch onto a restructured codebase whose files moved to new directories — cherry-pick by cherry-pick. Classifies every changed file, applies what can be applied mechanically, tries rename detection before patch surgery, surfaces conflicts in plain English, and finishes with a discard report of everything not carried over. Use when asked to rebase, cherry-pick, or "port" commits across a directory move or repo restructure, to replay feature commits onto a rebuilt foundation after a stack modernization (server framework, DB layer, or build gate swapped underneath), or to resume an in-progress porting queue.
---

# Commit Porter

Move a project's commits from an old layout onto a branch whose files live in
new places, in order, without losing anything silently. Three laws underneath
everything:

1. Nothing is discarded without a record. Every hunk that does not make it
   across goes into the discard report with the reason and the recovery
   command.
2. Nothing important is decided alone. Mechanical merges are done
   autonomously; judgment calls are surfaced to the user in plain English
   and wait for an answer.
3. Nothing outside the working branch is touched.

## Hard rules

- No git command that touches the network. Not `fetch`, `pull`, `push`,
  `ls-remote`, nothing — even if a shortcut seems to need one.
- Protected branches (ask which, once; default `main`): never check out,
  reset, rebase onto, or commit on them. Work only on the working branch the
  user names. Reading blobs/trees from a protected branch to restore files
  is fine; moving or rewriting its ref is not.
- Never force-push. Never rewrite any ref you did not create this session
  (amending your own just-created pick commit to eject contamination is
  allowed and preferred over carrying strays).
- Begin every pick with a clean tree (`git status --porcelain` shows no
  staged or unstaged changes). If it is dirty, stop and report.
- Every ported commit's message ends with a blank line and
  `(cherry picked from commit <full-sha>)`. Empty picks (fully superseded
  commits) are committed `--allow-empty` with the same trailer so the queue
  maps 1:1 into history.
- **Record who authored each side before narrating anything.** A working
  branch that integrates an upstream update is not "the user's restructure":
  provenance flips every attribution in the discard report and can flip
  decisions. Ask once; write the direction at the top of the report.
- **Name modules by function, never by project.** Inside a project, every
  file is the project's — `sellarioApi.ts` carries zero information. Worse,
  a project-branded clone of a canon module (`createGraphqlApi` under another
  name) launders integration debt into permanent structure: the divergence
  was never resolved, only renamed. A divergent copy of canon is either
  adapted to canon or contributed upstream (gaps in canon belong in ALL
  projects); rebranding-and-parking is never an option.
- **Restore verbatim means CONTENT, never form.** A file crossing trees
  keeps its logic and is conformed to the destination's conventions:
  extension by the target tree's rule (e.g. `.tsx` only when the file has
  JSX), import style to the directory's habit (extensioned or not), lint and
  format to the repo's own gates. Dropping files in with the source tree's
  names and idioms leaves a junk drawer inside a canon directory.
- **Git is the archive; the working tree is the integrated result.** Never
  create a port artifact whose value proposition is preservation (a parked
  sidecar, a kept-dead copy, a verbatim parallel package): the old versions
  live in the source branch and the pick sources. Judge every option by what
  it INTEGRATES, not what it preserves.
- **Audit your own question before asking it.** If every option you are
  about to offer defers the actual work ("as a follow-up", "not-yet-wired"),
  the menu is wrong: add the do-it-right option, or say plainly that it was
  not offered and why. A user's answer is only as good as the choices they
  were given — re-read your option texts as the user would before sending.
- **Ask for the governance model at intake: which files are canon.** Many
  repos treat whole subtrees (form inputs, shared components, scripts) as
  upstream-owned canon that projects NEVER modify — projects only add new
  files alongside. No merge heuristic (including "new structure wins")
  licenses editing canon; a pick that wants to change a canon file is a
  violation to SURFACE, not a merge to resolve. Divergent behavior goes in
  new files/names, with consumers repointed.
- **When a fork question has a sibling, ask the sibling.** If you had to ask
  about one architectural fork (two stacks, incompatible deps), scan for the
  parallel fork you are about to decide alone — it carries the same stakes.
- **Judge purpose-commits by their end-state, not their hunks.** A rebrand,
  rename, or policy commit exists to produce an observable state. Inventory
  where that state lives in the target tree and port or surface the gap;
  porting dead hunks faithfully is a failure mode, not fidelity.
- **Fix-forward commits fix mechanics only.** A repair commit (import paths,
  missing siblings, dependency declarations) never makes file-replacement or
  canon decisions; those go through the pick rules or a question.
- **A port is done when the project's own gates run** — typecheck, tests,
  verification scripts. If they were not run, the final report says so in
  those words, with the counts.
- **Dry-run the queue before picking** (`git merge-tree --write-tree -X
  find-renames=30% --merge-base=<sha>^ HEAD <sha>` per commit): it classifies
  the whole queue in seconds, offline, without touching the tree. Remember
  it measures against *current* HEAD — conflicts on files earlier picks will
  resurrect shrink as the queue lands.
- **A "clean" apply can land at a dead path.** New files added under old
  directories (src/components/…) apply cleanly into a tree that abandoned
  that root. Check every restored path against the anchor map, and test any
  path-remap script on ONE file before batching it — a wrong prefix silently
  builds a parallel phantom tree that later commits absorb.
- **Never trust a rename/location suggestion without a plausibility
  check.** Similarity pairing can propose splicing a component's translations
  into a generator template (translations.json.hbs) or its tests into an
  unrelated component. Follow only pairings whose names and roles line up.
- Never type into a terminal, tmux pane, or shell that is not yours. If the
  user explicitly asks for a live demonstration in a pane: target pane IDs
  (`%12`), never indices — indices renumber when panes open or close — and
  re-verify the pane's process and working directory immediately before
  every single send. If verification fails, say so and stop.

## One-time setup (first pick of a session)

1. Ask once, and record the answers: source branch, working branch,
   protected branches, where the discard report should live
   (default: `PORTING-DISCARDS.md` at the repo root), **and which side is
   upstream and which is the project** (see the provenance hard rule), plus
   any standing policy decisions the user volunteers (e.g. "prefer the
   boilerplate for auth") — they apply to every pick; write them into the
   report's header and cite them by name when a drop relies on one.
2. Build the queue and work it strictly in order:
   `git log --oneline --reverse $(git merge-base HEAD <source>)..<source>`
3. Build the anchor map — for each top-level path in the old layout, where it
   lives now. Derive it, don't guess:
   `git diff -M --name-status --find-renames=30% <merge-base> HEAD`
   plus existence probes (`git cat-file -e HEAD:<new-path>`) for paths the
   diff reports as separate delete+add. Write the map into the discard
   report's header; it is the reference for every later decision.
4. `git config rerere.enabled true` (repo-local) and tell the user you did.
5. If the working branch is a rebuilt foundation — the platform's stack was
   replaced under the project (server framework, DB layer, build/test gate)
   and the queue replays feature commits on top of it — read
   `references/modernization-replay.md` before the first pick. That scenario
   has overlap the conflict count cannot see: the foundation was built
   knowing the queue's future, so measure post-state, not just drift.

## Per commit

1. **Intake.** `scripts/port-pick.sh intake <sha> [ui-root [prefix...]]`
   prints the subject, the per-file change list, and for each file whether
   the target exists under the new root. Read it before doing anything.
2. **Classify every file** into exactly one class:
   - **unmoved** — same path exists on the working branch
   - **moved, alive** — exists at the anchored new path
   - **moved, refactored** — replaced, split, or renamed into something else
   - **dead target** — superseded; nothing corresponds to it anymore
   - **stack-incompatible domain** — both sides kept a parallel stack with
     mutually exclusive dependencies (two graphql servers, two TypeORM
     majors): the project's DOMAIN is rebuilt on the working branch's stack
     as part of the port (entities, resolvers, schema, migrations, tests,
     auth context), with the user's explicit sign-off on scope. NEVER parked
     beside it: git history already preserves every old version — a working
     tree that carries a dead parallel copy "so nothing is lost" is hedging,
     not safety. If the rebuild is too large for the session, say so and
     stop; do not substitute a parked copy for the integration.
   - **forbidden** — lockfiles, CI, and scaffolding the restructure replaced
     (Makefile, compose files, container configs). Never apply hunks from
     these; port their intent into the new equivalent instead.
   When in doubt between classes, grep the working tree for who imports the
   file before asking — a file with zero upstream consumers is wholesale
   (theirs); one with active upstream consumers is a merge or an intent port.
3. **Apply, cheapest first:**
   a. If everything is unmoved or likely rename-detected:
      `git cherry-pick -X find-renames=30% <sha>` — the merge machinery may
      carry the whole commit across the move by itself. If it explodes into
      `deleted by us` entries, `git cherry-pick --abort` and continue.
   b. Otherwise split the patch by destination and re-anchor:
      `git show <sha> -- <moved paths> | git apply -3 --directory=<new-root> -`
      `git show <sha> -- <unmoved paths> | git apply -3 -`
   c. Refactored targets: read `references/heuristics.md` (before the first
      conflict of the session, always) and port the intent by hand. In a
      modernization replay, `references/modernization-replay.md` governs the
      foundation-owned surfaces (registries, doctrine tests, generated
      artifacts, grants) the heuristics table does not cover.
   d. Same-path files the working branch deleted but never rewrote (the
      layout did not move, the integration dropped them): restore the
      commit's post-image verbatim — `git show <sha>:<path> > <path>` or
      `git archive <sha> -- <dir> | tar -x` for whole subsystems. Hand-merge
      only files both sides wrote.
   e. A commit that imports a file only a LATER commit creates (broken
      intermediate on the source branch): bring the file forward into this
      pick and record it — do not reproduce the break.
   f. Unchanged-at-commit siblings (files the pick's tree imports but the
      commit itself never touched) are part of a coherent restore: after the
      pick, typecheck or grep for unresolved module imports and restore those
      siblings from the same tree.
4. **Resolve conflicts** per the autonomy ladder below, surfacing each one
   in the plain-English format.
5. **Commit:** `scripts/port-pick.sh finish <sha>` reuses the original
   message and author and appends the cherry-pick trailer.
6. **Record:** update the discard report for this commit — kept, integrated,
   dropped, and the actual discarded content.

## Autonomy ladder

**Do alone, report in the log:** additions of project-only files; clean
path-anchored applies; branding swaps (names, strings, titles) where the
target file is unambiguous; merges where one side is purely additive.

**Do alone only with a confident heuristic, report prominently:** dropping
hunks whose only content is boilerplate churn the restructure already
superseded; merging import blocks (new structure's ordering, plus the
project's entries); translation/route/config tables (union, new ordering).

**Stop and ask:** any file deletion; any choice between project identity and
boilerplate structure where both changed the same lines for different
reasons; anything security-adjacent (auth, secrets, CORS, cookies); any hunk
where both sides changed the same line to do the same thing differently; any
doubt about which class a file is in. When asking, give the recommendation
and the reason — the user confirms, you do not make them design the fix.

## Surfacing a conflict (the required format)

No jargon: never "ours/theirs", "hunk", "preimage", "DU", "rename
detection", "3-way". Use these words instead:

> **File:** `web/src/app/Routes.tsx`, around line 40
> **Your branch has:** the file now lives here and builds routes as objects
> in a table, with sign-in handled by `pages/SignIn`.
> **The incoming commit wants:** to add five route stubs
> (district-managers, districts, offices, managers, representatives) to the
> old `src/app/state.tsx` version of this file.
> **Why it collided:** the old commit edits a file your branch replaced with
> two others, so git cannot line the versions up.
> **Recommendation:** add the five routes to the new route table in
> `web/src/utils/routes.tsx` (class: moved-refactored, heuristic:
> port-the-intent). Doing it now unless you object.

One conflict, one block, one recommendation. Never a wall of them: if a file
has more than three, summarize the pattern and show one example.

## The discard report

Live document, updated after every pick, finished at the end. Structure:

```
# Porting discards — <working-branch> ← <source-branch>, <date>

## The anchor map        (old path → new path, or → GONE)
## Summary table         (commit | kept | integrated | dropped)
## Per commit
### <sha> <subject>
#### Dropped — <reason category>   (one per piece, each with:)
   - the code itself, fenced, exactly as it was thrown away
   - where it would have gone
   - the plain-English reason
   - how to get it back: `git show <sha> -- <path>`
#### Integrated             (what was merged, and where it landed)
#### Kept whole              (what applied as-is)
```

Reason categories: **Superseded** (the restructure replaced this file),
**Dead target** (nothing corresponds anymore), **Already present** (your
branch already did this work), **User decision** (quote their words),
**Forbidden surface** (lockfiles/CI/scaffolding — regenerated or ported, not
merged). Group by category inside each commit so nothing reads as noise.

## Signs you must stop entirely

- The tree is dirty and it is not yours.
- A pick wants to change a protected branch or a ref you did not create.
- The queue's merge-base no longer matches the recorded one.
- You cannot tell which class a file is in.
