#!/usr/bin/env python3
"""Flatten a feature branch to one commit on a matching integration branch,
with the agent docs pulled out of the index first.

    flatten_branch.py --feature feature/<name> [--trunk origin/main] [--fetch]
                       [--integration integration/<name>] [--docs <pathspec>...]
                       [--no-docs-from-ignore] [--message <text>]
                       [--replace-integration] [--dry-run]

Why: planning notes and other agent docs are committed on the feature branch
as the work goes (they are never committed on trunk), so the branch is a mess
to rebase and the docs are scattered through its history. One `reset --soft`
to the commit the branch started from puts every change — and every doc — in
one index: the docs come out in one command, and the one remaining commit
rebases onto trunk with a single round of conflicts. It is re-split into
logical commits afterwards with the commit-splitter skill.

What it does (live mode), all on the integration branch — `feature/<name>` is
never moved, it stays as the record of the work:

  1. preflight: clean index and working tree, trunk and feature refs exist,
     base = `git merge-base <trunk> <feature>`, integration branch is new or
     an ancestor of the feature tip (otherwise refuse unless --replace);
  2. `git switch -c integration/<name>` at the feature tip;
  3. `git reset --soft <base>` — the whole branch is now in the index;
  4. verify the index diff equals the branch diff; `git rm --cached` the docs
     (they stay on disk); verify none remain in the index;
  5. one squash commit (`--no-verify`: it is transient and re-split later).

Then: `git rebase <trunk>`, resolve, run the gate, `git reset --soft <trunk tip>`
and hand the staged lump to commit-splitter.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from collections import Counter


class Fail(Exception):
    pass


def git(*args: str, env: dict | None = None, inp: str | None = None, check: bool = True) -> str:
    r = subprocess.run(['git', *args], env=env, input=inp, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise Fail(f'git {" ".join(args)} failed:\n{r.stderr.strip() or r.stdout.strip()}')
    return r.stdout


def git_rc(*args: str, env: dict | None = None) -> int:
    """Exit code of a git command (for --is-ancestor style probes)."""
    return subprocess.run(['git', *args], env=env, capture_output=True, text=True).returncode


def ref_exists(ref: str, env: dict) -> bool:
    return git('rev-parse', '--verify', '--quiet', f'refs/heads/{ref}', env=env, check=False).strip() != '' \
        or git('rev-parse', '--verify', '--quiet', ref, env=env, check=False).strip() != ''


def shortstat(rev_range: str, env: dict) -> str:
    return git('diff', '--shortstat', rev_range, env=env).strip()


def summarise(paths: list[str]) -> str:
    tops = Counter(p.split('/', 1)[0] + ('/' if '/' in p else '') for p in paths)
    return ', '.join(f'{k} ({v})' if v > 1 else k for k, v in sorted(tops.items()))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--feature', required=True, help='the feature branch, e.g. feature/reporting')
    ap.add_argument('--trunk', default='origin/main', help='what will be rebased onto (default origin/main)')
    ap.add_argument('--fetch', action='store_true', help='git fetch origin first')
    ap.add_argument('--integration', help='branch to create (default: feature/ replaced by integration/)')
    ap.add_argument('--docs', nargs='*', default=[], help='pathspecs of agent docs to pull out of the index')
    ap.add_argument('--no-docs-from-ignore', action='store_true',
                    help='do not add tracked-but-ignored files (default: they are all docs)')
    ap.add_argument('--message', help='squash commit subject (default: generated)')
    ap.add_argument('--replace-integration', action='store_true',
                    help='move an existing integration branch that is not an ancestor of the feature tip')
    ap.add_argument('--dry-run', action='store_true', help='show the plan and the docs; change nothing')
    a = ap.parse_args()
    env = dict(os.environ)
    env.pop('GIT_INDEX_FILE', None)
    try:
        return run(a, env)
    except Fail as e:
        sys.stdout.flush()
        print(f'error: {e}', file=sys.stderr)
        return 1


def run(a: argparse.Namespace, env: dict) -> int:
    if a.fetch:
        git('fetch', '--quiet', 'origin', env=env)
    # ------------------------------------------------------------ preflight
    if not ref_exists(a.feature, env):
        raise Fail(f'branch {a.feature} does not exist')
    if not ref_exists(a.trunk, env):
        raise Fail(f'trunk ref {a.trunk} does not exist (fetch first, or pass --trunk)')
    current = git('branch', '--show-current', env=env).strip()
    if current != a.feature:
        raise Fail(f'checkout is {current or "detached"}, not {a.feature}: switch to the feature branch first')
    dirty = git('status', '--porcelain', '--untracked-files=no', env=env).strip()
    if dirty:
        raise Fail('the index or working tree has uncommitted changes; commit or stash them first — '
                   'a staged change would silently join the squash:\n' + dirty)
    untracked = [ln[3:] for ln in git('status', '--porcelain', '--untracked-files=normal', env=env).splitlines()
                 if ln.startswith('??')]
    integration = a.integration or a.feature.replace('feature/', 'integration/', 1)
    if integration == a.feature:
        raise Fail('the integration branch must differ from the feature branch (pass --integration)')

    feature_tip = git('rev-parse', a.feature, env=env).strip()
    base = git('merge-base', a.trunk, a.feature, env=env).strip()
    n_commits = int(git('rev-list', '--count', f'{base}..{a.feature}', env=env).strip())
    exists = ref_exists(integration, env)
    ancestor = exists and git_rc('merge-base', '--is-ancestor', integration, a.feature, env=env) == 0
    if exists and not ancestor and not a.replace_integration:
        old = git('rev-parse', '--short', integration, env=env).strip()
        raise Fail(f'{integration} exists at {old} and is not an ancestor of {a.feature}; '
                   'pass --replace-integration to move it (old tip stays in the reflog) or --integration <other>')

    # ------------------------------------------------------------- the docs
    docs: list[str] = []
    if not a.no_docs_from_ignore:
        docs += [p for p in git('ls-files', '-ci', '--exclude-standard', env=env).splitlines() if p]
    if a.docs:
        docs += [p for p in git('ls-files', '--', *a.docs, env=env).splitlines() if p]
    docs = sorted(set(docs))
    changed = [p for p in git('diff', '--name-only', f'{base}..{a.feature}', env=env).splitlines() if p]
    docs_changed = sorted(set(docs) & set(changed))

    # ---------------------------------------------------------------- plan
    print(f'feature      {a.feature} @ {feature_tip[:10]} — {n_commits} commit(s) since {base[:10]} '
          f'({git("log", "-1", "--format=%s", base, env=env).strip()})')
    print(f'trunk        {a.trunk} @ {git("rev-parse", "--short", a.trunk, env=env).strip()}; '
          f'{git("rev-list", "--count", f"{a.feature}..{a.trunk}", env=env).strip()} new commit(s) to rebase onto')
    print(f'integration  {integration}: ' + ('to be created at the feature tip' if not exists else
                                              'exists, ancestor of the feature tip — moved to it' if ancestor else
                                              'exists, NOT an ancestor — will be moved (old tip in the reflog)'))
    print(f'squash       {shortstat(f"{base}..{a.feature}", env)} — everything above {base[:10]} into one index')
    print(f'docs out     {len(docs_changed)} tracked file(s) to pull out of the index: {summarise(docs_changed) or "-"}')
    if not docs_changed and not a.no_docs_from_ignore:
        print('             note: nothing tracked is ignored by the current rules; if docs were committed '
              'without an ignore rule, name them with --docs')
    if untracked:
        print(f'untracked    {len(untracked)} file(s) stay untracked and untouched: {summarise(untracked)}')
    if a.dry_run:
        print('\nDRY RUN: nothing changed. Re-run without --dry-run to flatten.')
        return 0

    # ---------------------------------------------------------------- live
    if exists:
        git('switch', '-C', integration, env=env)
    else:
        git('switch', '-c', integration, env=env)
    git('reset', '--soft', base, env=env)
    staged = git('diff', '--cached', '--shortstat', env=env).strip()
    branch = shortstat(f'{base}..{feature_tip}', env)
    if staged != branch:
        raise Fail(f'the index ({staged}) does not match the branch ({branch}); stop and inspect')

    if docs_changed:
        git('rm', '-r', '-q', '--cached', '--', *docs_changed, env=env)
    leftover = sorted(set(docs_changed) & set(git('diff', '--cached', '--name-only', env=env).splitlines()))
    if leftover:
        raise Fail(f'docs still in the index: {leftover[:10]}')

    subject = a.message or f'squash({integration.split("/", 1)[-1]}): {n_commits} commits flattened for rebase'
    body = (f'\nFlattened from {a.feature} @ {feature_tip} down to {base} '
            f'({git("log", "-1", "--format=%s", base, env=env).strip()}). '
            f'Transient: re-split into logical commits with commit-splitter after the rebase. '
            f'{len(docs_changed)} agent doc(s) pulled out of the index (kept on disk).\n')
    with tempfile.NamedTemporaryFile('w', delete=False, suffix='.txt') as mf:
        mf.write(subject + '\n' + body)
        msgfile = mf.name
    try:
        git('commit', '-q', '--no-verify', '-F', msgfile, env=env)
    finally:
        os.unlink(msgfile)
    squash = git('rev-parse', 'HEAD', env=env).strip()
    print(f'\nsquash commit {squash[:10]} on {integration}; {a.feature} untouched @ {feature_tip[:10]}')
    print(f'  git log -1 --format=%h %s HEAD -> {git("log", "-1", "--format=%h %s", env=env).strip()}')
    print(f'  git diff --stat HEAD~1 HEAD | tail -1 -> {git("diff", "--shortstat", "HEAD~1", "HEAD", env=env).strip()}')
    print('\nnext:')
    print(f'  git tag squash/{integration.split("/", 1)[-1]} {squash[:10]}   # optional: keeps "split from" refs resolvable')
    print(f'  git -c core.hooksPath=/nonexistent rebase {a.trunk}   # one commit, one round of conflicts; '
          'resolve with the resolve-merge-conflicts skill')
    print('  run the gate; then: git reset --soft <trunk tip> and hand the staged lump to commit-splitter')
    return 0


if __name__ == '__main__':
    sys.exit(main())
