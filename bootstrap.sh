#!/usr/bin/env bash
# Clone the sub-projects in repos.yaml.
#   ./bootstrap.sh                      clone the missing sub-projects into this workspace
#   ./bootstrap.sh <branch>             the same, then create or switch to <branch> in each sub-project
#   ./bootstrap.sh --new <dir> [branch] create a second workspace: clone the spec repo to <dir>, then clone the sub-projects
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

if [ "${1:-}" = "--new" ]; then
  target="${2:?usage: bootstrap.sh --new <dir> [branch]}"
  [ -e "$target" ] && { echo "already exists: $target" >&2; exit 1; }
  url="$(git -C "$here" remote get-url origin 2>/dev/null || echo "$here")"
  git clone -q "$url" "$target"
  exec "$target/bootstrap.sh" "${3:-}"
fi

branch="${1:-}"
cd "$here"

# Each sub-project directory must be in .gitignore. If it is not, `git add -A` adds the
# nested repo to the spec repo.
missing=""
while IFS= read -r line; do
  case "$line" in ''|'#'*) continue ;; esac
  dir="$(echo "${line%%:*}" | tr -d '[:space:]')"
  git check-ignore -q "$dir/" || missing="$missing$dir/\n"
done < repos.yaml
if [ -n "$missing" ]; then
  printf 'These sub-project directories are not in .gitignore. Add these lines to .gitignore, then run bootstrap.sh again:\n%b' "$missing" >&2
  exit 1
fi

while IFS= read -r line; do
  case "$line" in ''|'#'*) continue ;; esac
  dir="${line%%:*}"; url="${line#*: }"
  dir="$(echo "$dir" | tr -d '[:space:]')"; url="$(echo "$url" | tr -d '[:space:]')"
  if [ -d "$dir/.git" ]; then
    echo "exists $dir"
  else
    git clone -q "$url" "$dir" && echo "clone $dir"
  fi
  if [ -n "$branch" ]; then
    git -C "$dir" switch -q "$branch" 2>/dev/null || git -C "$dir" switch -q -c "$branch"
    echo "  $dir -> $branch"
  fi
done < repos.yaml
