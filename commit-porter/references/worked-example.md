# Worked example — "Rebrand to Sellario; add domain route stubs" (f037067f)

A real pick from the Sellario port, examined in full. Seven files, three
classes, no two resolutions alike — a good calibration case.

## Intake

```
M  index.html                    → moved-alive  (web/index.html exists)
M  public/manifest.json          → moved-refactored (web/public does not exist)
M  src/app/Routes.tsx            → moved-alive  (web/src/app/Routes.tsx exists)
M  src/app/state.tsx             → moved-refactored (split into state.ts + store)
M  src/app/styles.tsx            → moved-alive  (web/src/app/styles.tsx exists)
M  src/types/emotion-theme.d.ts  → dead target (replaced by theme.d.ts + vendor.d.ts)
M  vitest.config.ts              → moved-alive  (web/vitest.config.ts exists)
```

## Resolutions

**index.html, Routes.tsx, styles.tsx, vitest.config.ts** — Class: moved,
alive. `git show f037067f -- index.html src/app/Routes.tsx src/app/styles.tsx
vitest.config.ts | git apply -3 --directory=web -`. The rebrand strings land
where they belong; any inline conflict markers are resolved by the identity
heuristic (project's brand wins).

**public/manifest.json** — Class: moved, refactored. The new tree dropped
the PWA manifest entirely. Payload test: the observable difference is the
browser tab title, install name, and theme colors saying "Sellario."
Recommendation: resurrect the whole file from the incoming commit
(`git show f037067f:public/manifest.json` → `web/public/manifest.json`) —
but this is a file creation, which is a stop-and-ask, not a solo call.

**src/app/state.tsx** — Class: moved, refactored. The boilerplate split this
file into `web/src/app/state.ts` + store wiring, and moved routing into
`web/src/utils/routes.tsx`. The incoming diff carries two payloads: five
route stubs (district-managers, districts, offices, managers,
representatives, all rendering Dashboard) and a `useCurrentUser` hook. Port
both into the new route table and state file; discard the diff itself.
This is where "apply the patch" is the wrong instinct entirely.

**src/types/emotion-theme.d.ts** — Class: dead target. The diff is 60 lines
of type deletions in a file the boilerplate already replaced wholesale.
Payload test: deleting it changes nothing observable in the new tree.
Dropped as Superseded, recorded, recoverable with
`git show f037067f -- src/types/emotion-theme.d.ts`.

## What the discard report entry looks like

> ### f037067f Rebrand to Sellario; add domain route stubs
> **Kept whole:** 4 files applied under `web/` (branding strings).
> **Integrated:** 5 route stubs → `web/src/utils/routes.tsx`;
> `useCurrentUser` → `web/src/app/state.ts`.
> **Dropped — Superseded:** emotion-theme.d.ts type deletions (file replaced
> by theme.d.ts/vendor.d.ts; no observable payload).
> Recover: `git show f037067f -- src/types/emotion-theme.d.ts`
> **Asked:** resurrection of `web/public/manifest.json` (file creation).

## Calibration notes

- The easy class (moved-alive) was 4 of 7 files — most volume, no judgment.
- Both judgment calls were *not* merge questions at all; they were "where
  does this intent live now" questions. That is the normal shape of the
  hard 20%.
- Rename detection alone could not have carried this commit even at a low
  threshold: two targets have no successor. Mechanical tools handle the
  bulk; this file's last two entries are why the skill exists.
