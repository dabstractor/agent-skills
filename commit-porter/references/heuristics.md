# Keep, integrate, or drop — the decision procedure

Read this before the first conflict of a session. Work the questions in
order; the first one that answers decides.

## The three questions

**1. Where did this file go?** (the class from SKILL.md). This decides the
*arena* before any code is read. Unmoved and moved-alive → real merge.
Refactored → port intent, discard the diff. Dead target → discard, record.
Forbidden → port intent into the new equivalent, discard the diff.

**2. Is the change identity or structure?** Identity = names, brands, copy,
routes, feature flags, domain strings — the project's voice. Structure =
build wiring, lint rules, import ordering, style systems, healthchecks, port
contracts — the scaffold's bones. **Identity changes ride across. Structure
changes are already done by the restructure; the incoming version of them is
the old world.**

**3. Is it already done in spirit?** Grep the new tree for the incoming
addition's identifiers before merging anything: a new export name, a route
string, a component name. If the new tree has it (the restructure may have
absorbed it), drop as Already-present and record where it lives now.

## Which side is "the old version"

Inside any conflict block: the **context lines** around the incoming change
describe the old world (old import paths, old directory names, old patterns
like `containers/` vs `pages/`, old theme systems). Your branch's side is
the current truth. For genuinely tangled files, look at the parent version
directly — `git show <sha>^:<path>` — so you can see all three versions:
what they agreed on, what the project changed, what the restructure changed.

## Line-level patterns

| Pattern | Resolution |
|---|---|
| New file, project-only path | Keep whole. Never conflicts. |
| Branding strings/titles/manifest | Keep project's; drop boilerplate's. |
| Import block collisions | New structure's ordering and paths win; add the project's modules to it. |
| Route tables, menus, nav | Union. New structure's shape and order; project's entries added. |
| Translation JSON | Union per key; project's values win for project features. |
| Config/package manifests | Never merge hunks. Take new structure's file; re-declare project's additions; regenerate (lockfiles). |
| Two implementations of one idea | New structure's location wins; port only behavior differences you can name out loud. If you cannot name one, drop as Superseded. CAVEAT: this heuristic yields to the repo's governance model — see the canon rule in SKILL.md. |
| Project needs symbols the new structure's util dropped | Union-add the missing exports into the new structure's file, marked with a comment; do not resurrect the old file. (Additive only — flag it if the file is canon and the project wants zero diff.) |
| Directory flattening (containers/X → components/X) | Collapse one `../` in every relative import — a naive `s|containers/X|X|` leaves every path one level too deep. Compute the prefix per file; test on one file first. |
| Slice/translation namespace strings still naming the old layout | Leave them: they are opaque IDs; renaming risks i18n/store lookups. Record as cosmetic debt. |
| Deletion of something the project imports | Stop and ask. |
| Same line changed both sides for the same purpose | Stop and ask. |
| Hunks that only touch lines the restructure rewrote (style churn, import reordering, format sweeps) | Discard the churn, extract the semantic payload (new strings/routes/exports), re-express in the new file's idiom. |
| Commit references a module that only exists in a LATER source commit | Bring the module forward into this pick; record the broken intermediate. |
| A commit whose PURPOSE is a global end-state (rebrand, rename, policy) | Do not judge it by hunk fidelity. Inventory where that end-state lives in the TARGET tree (names, strings, titles, manifests, tests asserting them); port or surface the gap. A purpose-commit that lands 3 of 100 surfaces is a failed port, not a faithful one. |

## The payload test

When a hunk mixes real content with boilerplate churn, ask: *if I deleted
this entire hunk, what would the app no longer do, say, or route?* That
observable difference — and nothing else — is the payload. Carry the payload,
discard the wrapping. If the answer is "nothing observable," the whole hunk
is Superseded.

## Stop-and-ask smells

Security-adjacent lines (auth flows, secrets, cookie/CORS settings). Whole
file deletions. Anything where "keep both" would be a resolution — that is
not a resolution, it is a postponement. Anything you would have trouble
explaining to the user in one sentence — if you cannot say it plainly, you
do not understand it well enough to decide it alone.

## Recovery is always one command

Nothing discarded is ever gone: `git show <sha> -- <path>` prints the exact
original hunk. Say so in every discard entry. The report exists so nobody
ever has to trust memory or re-derive a decision.
