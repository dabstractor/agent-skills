#!/usr/bin/env bash
# Deterministic helpers for the commit-porter skill. No network, ever.
#
#   port-pick.sh guard                     exit 0 iff tree is clean (untracked ok)
#   port-pick.sh intake <sha> [root [prefix...]]
#                                          per-file status + existence probes
#                                          under <root> for paths matching
#                                          <prefix...> (default root: web)
#   port-pick.sh finish <sha>              commit staged changes reusing the
#                                          source message and author, with the
#                                          cherry-pick trailer appended
set -euo pipefail

die() { printf 'port-pick: %s\n' "$1" >&2; exit 1; }

cmd_guard() {
  if ! git diff --quiet && git diff --cached --quiet 2>/dev/null; then :; fi
  if [ -n "$(git diff --name-only)" ] || [ -n "$(git diff --cached --name-only)" ]; then
    git status --short >&2
    die "tree is dirty; clean it (or commit) before porting"
  fi
  echo "tree clean"
}

cmd_intake() {
  local sha="$1" root="${2:-web}"; shift 2 || true
  git show --format='%H%n%s' --name-status "$sha" | head -1
  git show --format= --name-status "$sha"
  echo "-- existence under $root (for paths beginning: ${*:-<everything>}) --"
  while read -r status path; do
    [ -n "$path" ] || continue
    local matched=0 pfx
    if [ "$#" -gt 0 ]; then
      for pfx in "$@"; do case "$path" in "$pfx"*) matched=1; break ;; esac; done
    else
      matched=1
    fi
    [ "$matched" = 1 ] || continue
    if git cat-file -e "HEAD:$root/$path" 2>/dev/null; then
      printf 'ALIVE  %s%s -> %s/%s\n' "$status" " $path" "$root" "$path"
    else
      printf 'GONE   %s%s (no %s/%s on HEAD)\n' "$status" " $path" "$root" "$path"
    fi
  done < <(git show --format= --name-status "$sha" | sed 's/\t/ /')
}

cmd_finish() {
  local sha="$1"
  [ -n "$(git diff --cached --name-only)" ] || die "nothing staged to commit"
  local full msg_file
  full="$(git rev-parse "$sha")"
  msg_file="$(mktemp)"
  trap 'rm -f "$msg_file"' EXIT
  git log -1 --format=%B "$sha" >"$msg_file"
  printf '\n(cherry picked from commit %s)\n' "$full" >>"$msg_file"
  git commit --no-verify \
    --author="$(git log -1 --format='%an <%ae>' "$sha")" \
    --date="$(git log -1 --format=%aD "$sha")" \
    -F "$msg_file"
  git log -1 --format='committed: %h %s'
}

case "${1:-}" in
  guard)  shift; cmd_guard "$@" ;;
  intake) shift; [ $# -ge 1 ] || die "usage: port-pick.sh intake <sha> [root [prefix...]]"; cmd_intake "$@" ;;
  finish) shift; [ $# -ge 1 ] || die "usage: port-pick.sh finish <sha>"; cmd_finish "$@" ;;
  *) sed -n '2,15p' "$0" >&2; exit 1 ;;
esac
