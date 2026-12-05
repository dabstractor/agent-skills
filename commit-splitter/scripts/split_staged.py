#!/usr/bin/env python3
"""Split everything in the staging area into concept commits — without ever
reading the working tree.

    split_staged.py inspect [--paths <path>...] [--max-hunks N]
    split_staged.py run <spec.json> [--dry-run] [--no-verify-all]

Why a temporary index: another agent may be editing the working tree while
this runs, or the user has unstaged edits beside the staged ones. `git add`
and `git commit <path>` read the working tree; this tool never does. Whole
files are copied from the staged tree (`git write-tree` → `update-index
--index-info`), and hunks are applied with `git apply --cached` from the diff between what the
previous commit holds for the file and the staged tree's version of it.

Spec (JSON):

    {
      "groups": [
        {
          "subject": "feat(api): expose reports over GraphQL",   # or "message": full text
          "body": "optional body paragraphs",
          "paths": ["api/schema.graphql"],                        # exact staged paths
          "prefixes": ["api/src/reporting/"],                     # every staged path under these
          "exclude": ["api/src/reporting/ats/"],                  # paths or prefixes left for another group
          "partial": {"README.md": [1, 4], "api/x.ts": "rest"}    # hunk indices (1-based) in the diff
        }                                                          # at the moment this group runs, or "rest"
      ]
    }

Rules the spec must satisfy (checked before anything is committed):
  * every staged path belongs to exactly one group, except a `partial` file,
    which may appear in several groups — explicit indices first, "rest" after;
  * a path is never both whole and partial;
  * groups commit in order; the hooks run on the final commit only
    (--no-verify on the rest) unless --no-verify-all is given.

`run` ends by proving the final HEAD tree equals the staged tree.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile

MAX_SUBJECT = 72


class Fail(Exception):
    pass


def git(*args: str, env: dict | None = None, inp: str | None = None) -> str:
    """Run git in the repo; a non-zero exit is a failure with its stderr shown."""
    r = subprocess.run(['git', *args], env=env, input=inp, capture_output=True, text=True)
    if r.returncode != 0:
        raise Fail(f'git {" ".join(args)} failed:\n{r.stderr.strip() or r.stdout.strip()}')
    return r.stdout


def hooks_note(env: dict) -> str:
    """Where the hooks would run from, and whether that place exists."""
    r = subprocess.run(['git', 'config', 'core.hooksPath'], env=env, capture_output=True, text=True)
    path = r.stdout.strip()
    if path:
        where = path if os.path.isabs(path) else os.path.join(os.getcwd(), path)
        return f'core.hooksPath={path} ({"exists" if os.path.isdir(where) else "missing: no hooks will run"})'
    top = git('rev-parse', '--show-toplevel', env=env).strip()
    return f'.git/hooks ({"exists" if os.path.isdir(os.path.join(top, ".git", "hooks")) else "no hooks dir"})'


def staged(env: dict) -> list[tuple[str, str]]:
    """(status, path) for every staged change against HEAD, renames split into D + A."""
    out = git('diff', '--cached', '--name-status', '--no-renames', 'HEAD', env=env)
    return [(line.split('\t', 1)[0], line.split('\t', 1)[1]) for line in out.splitlines() if line]


def hunk_headers(patch: str) -> list[str]:
    return [ln.rstrip('\n') for ln in patch.splitlines(keepends=True) if ln.startswith('@@')]


def filter_hunks(patch: str, keep: set[int] | None) -> str:
    """Keep the file headers and the chosen 1-based hunks; None keeps every hunk."""
    out: list[str] = []
    idx, keep_cur = 0, keep is None
    for ln in patch.splitlines(keepends=True):
        if ln.startswith('@@'):
            idx += 1
            keep_cur = keep is None or idx in keep
            if keep_cur:
                out.append(ln)
            continue
        if idx == 0 or keep_cur:
            out.append(ln)
    return ''.join(out)


def expand(group: dict, staged_paths: set[str]) -> set[str]:
    got = set(group.get('paths', []))
    for p in group.get('prefixes', []):
        got |= {s for s in staged_paths if s.startswith(p)}
    for x in group.get('exclude', []):
        got -= {s for s in got if s == x or (x.endswith('/') and s.startswith(x))}
    return got


def check_partition(groups: list[dict], staged_paths: set[str]) -> dict[str, int]:
    """Every staged path in exactly one group; partials exactly the leftovers. Whole ≠ partial."""
    whole: dict[str, list[int]] = {}
    for i, g in enumerate(groups, 1):
        for p in expand(g, staged_paths):
            whole.setdefault(p, []).append(i)
    dups = {p: ix for p, ix in whole.items() if len(ix) > 1}
    partial: dict[str, list[int]] = {}
    for i, g in enumerate(groups, 1):
        for p in g.get('partial', {}):
            partial.setdefault(p, []).append(i)
            if p in whole:
                raise Fail(f'{p} is both a whole file (group {whole[p][0]}) and partial (group {i})')
    missing = sorted(staged_paths - set(whole) - set(partial))
    extra = sorted((set(whole) | set(partial)) - staged_paths)
    orphan_partial = sorted(set(partial) - staged_paths)
    if dups or missing or extra or orphan_partial:
        raise Fail(
            'partition error:\n'
            f'  in several groups: {dups or "-"}\n'
            f'  staged but in no group: {missing or "-"}\n'
            f'  not staged: {extra or orphan_partial or "-"}'
        )
    for i, g in enumerate(groups, 1):
        if not (g.get('subject') or g.get('message')):
            raise Fail(f'group {i} has no subject or message')
        subj = (g.get('subject') or g['message'].splitlines()[0]) if g.get('message', '') else g.get('subject', '')
        if len(subj) > MAX_SUBJECT:
            print(f'  note: group {i} subject is {len(subj)} chars (>{MAX_SUBJECT})', file=sys.stderr)
    return {p: ix[0] for p, ix in whole.items()}


def message_of(group: dict) -> str:
    if group.get('message'):
        return group['message'].rstrip('\n') + '\n'
    msg = group['subject'].rstrip('\n') + '\n'
    if group.get('body'):
        msg += '\n' + group['body'].rstrip('\n') + '\n'
    return msg


# --------------------------------------------------------------------- inspect
def cmd_inspect(args: argparse.Namespace, env: dict) -> None:
    rows = staged(env)
    if not rows:
        raise Fail('nothing is staged')
    paths = {p for _, p in rows}
    head = git('log', '-1', '--format=%h %s', env=env).strip()
    counts: dict[str, int] = {}
    for s, _ in rows:
        counts[s] = counts.get(s, 0) + 1
    print(f'{len(rows)} staged paths against HEAD {head}')
    print(f'  {", ".join(f"{k} {v}" for k, v in sorted(counts.items()))}')
    print(f'  hooks: {hooks_note(env)}')
    only = set(args.paths or [])
    numstat = {}
    for line in git('diff', '--cached', '--numstat', '--no-renames', 'HEAD', env=env).splitlines():
        a, d, p = line.split('\t', 2)
        numstat[p] = (a, d)
    print('  (M = modified: hunk headers follow; A/D = whole-file, no hunks to split)')
    for s, p in rows:
        if only and p not in only:
            continue
        if not s.startswith('M'):
            print(f'{s:3}{p}')
            continue
        a, d = numstat.get(p, ('?', '?'))
        hunks = hunk_headers(git('diff', '--cached', '--no-renames', 'HEAD', '--', p, env=env))
        print(f'{s:3}{p}  (+{a}/-{d}, {len(hunks)} hunks)')
        for n, h in enumerate(hunks[: args.max_hunks], 1):
            print(f'      {n:2d} {h[:110]}')
        if len(hunks) > args.max_hunks:
            print(f'      ... {len(hunks) - args.max_hunks} more')


# ------------------------------------------------------------------------ run
def cmd_run(args: argparse.Namespace, env: dict) -> None:
    spec = json.load(open(args.spec))
    groups = spec.get('groups') or []
    if not groups:
        raise Fail('spec has no groups')
    rows = staged(env)
    if not rows:
        raise Fail('nothing is staged')
    if git('ls-files', '-u', env=env).strip():
        raise Fail('the index has unmerged entries')
    staged_paths = {p for _, p in rows}
    check_partition(groups, staged_paths)

    save = git('write-tree', env=env).strip()  # the whole staged tree, captured once
    head0 = git('rev-parse', 'HEAD', env=env).strip()
    print(f'staged tree {save[:10]} from HEAD {head0[:10]}, {len(staged_paths)} paths')
    print(f'hooks: {hooks_note(env)}')
    print(f'mode: {"DRY RUN (nothing is committed)" if args.dry_run else "COMMIT"}')

    fd, tmp_index = tempfile.mkstemp(prefix='split-index-')
    os.close(fd)
    os.unlink(tmp_index)
    env_idx = dict(env, GIT_INDEX_FILE=tmp_index)
    git('read-tree', 'HEAD', env=env_idx)
    last = head0

    for n, g in enumerate(groups, 1):
        if not args.dry_run:
            cur = git('rev-parse', 'HEAD', env=env).strip()
            if cur != last:
                raise Fail(f'HEAD moved under us before group {n}: {last[:10]} -> {cur[:10]}; stop and look')
        paths = sorted(expand(g, staged_paths))
        present = {ln.split('\t', 1)[1] for ln in git('ls-tree', '-r', save, '--', *paths, env=env_idx).splitlines()} if paths else set()
        if present:
            listing = git('ls-tree', '-r', save, '--', *sorted(present), env=env_idx)
            git('update-index', '--index-info', env=env_idx, inp=listing)
        for gone in sorted(set(paths) - present):  # deletions
            git('update-index', '--force-remove', '--', gone, env=env_idx)

        applied = []
        for p, sel in g.get('partial', {}).items():
            # index (== previous commit for this file) -> staged tree; never the working tree.
            patch = git('diff', '-R', '--cached', save, '--', p, env=env_idx)
            total = len(hunk_headers(patch))
            if sel == 'rest':
                keep, chosen = None, f'rest ({total} hunks)'
            else:
                keep = set(sel)
                bad = sorted(keep - set(range(1, total + 1)))
                if bad:
                    raise Fail(f'group {n}: {p} hunk(s) {bad} do not exist — only {total} hunk(s) remain here')
                patch = filter_hunks(patch, keep)
                chosen = f'hunks {sorted(keep)} of {total}'
            if not patch.strip():
                raise Fail(f'group {n}: nothing left to apply for {p} (already committed by an earlier group?)')
            git('apply', '--cached', '-', env=env_idx, inp=patch)
            applied.append(f'{p}: {chosen}')
            for h in hunk_headers(patch):
                applied.append(f'      {h[:110]}')

        files = len([x for x in git('diff', '--cached', '--name-only', 'HEAD', env=env_idx).splitlines() if x])
        subject = message_of(g).splitlines()[0]
        if args.dry_run:
            print(f'{n:2d}. [dry] {subject}  ({files} files)')
        else:
            verify = [] if (n == len(groups) and not args.no_verify_all) else ['--no-verify']
            with tempfile.NamedTemporaryFile('w', delete=False, suffix='.txt') as mf:
                mf.write(message_of(g))
                msgfile = mf.name
            try:
                git('commit', '-q', *verify, '-F', msgfile, env=env_idx)
            finally:
                os.unlink(msgfile)
            last = git('rev-parse', 'HEAD', env=env).strip()
            print(f'{n:2d}. {git("log", "-1", "--format=%h", env=env).strip()} {subject}  ({files} files)')
        for line in applied:
            print(f'      partial {line}' if not line.startswith('      ') else line)

    os.unlink(tmp_index)
    final = save if args.dry_run else git('rev-parse', 'HEAD^{tree}', env=env).strip()
    if final != save:
        raise Fail(f'final tree {final[:10]} differs from the staged tree {save[:10]} — nothing is lost, the index still holds it')
    print('OK: final tree == staged tree. The real index was never touched and now equals HEAD.' if not args.dry_run
          else 'OK: dry run applies cleanly and reproduces the staged tree; commit with the same spec (drop --dry-run).')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    i = sub.add_parser('inspect', help='what is staged; hunk headers of modified files')
    i.add_argument('--paths', nargs='*', help='only these paths')
    i.add_argument('--max-hunks', type=int, default=12, help='hunk headers to print per file (default 12)')
    r = sub.add_parser('run', help='validate the spec and commit it (or --dry-run)')
    r.add_argument('spec')
    r.add_argument('--dry-run', action='store_true', help='apply everything in a scratch index and report; commit nothing')
    r.add_argument('--no-verify-all', action='store_true', help='skip the hooks on the final commit too')
    args = ap.parse_args()
    env = dict(os.environ)
    env.pop('GIT_INDEX_FILE', None)
    try:
        {'inspect': cmd_inspect, 'run': cmd_run}[args.cmd](args, env)
        return 0
    except Fail as e:
        sys.stdout.flush()
        print(f'error: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
