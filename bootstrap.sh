#!/usr/bin/env bash
# 依 repos.yaml clone 子專案。
#   ./bootstrap.sh                      在目前的 workspace clone 缺少的子專案
#   ./bootstrap.sh <branch>             同上，並在每個子專案建立或切換到 <branch>
#   ./bootstrap.sh --new <dir> [branch] 建立第二個 workspace：clone spec repo 到 <dir>，再 clone 子專案
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

if [ "${1:-}" = "--new" ]; then
  target="${2:?用法：bootstrap.sh --new <dir> [branch]}"
  [ -e "$target" ] && { echo "已經存在：$target" >&2; exit 1; }
  url="$(git -C "$here" remote get-url origin 2>/dev/null || echo "$here")"
  git clone -q "$url" "$target"
  exec "$target/bootstrap.sh" "${3:-}"
fi

branch="${1:-}"
cd "$here"
while IFS= read -r line; do
  case "$line" in ''|'#'*) continue ;; esac
  dir="${line%%:*}"; url="${line#*: }"
  dir="$(echo "$dir" | tr -d '[:space:]')"; url="$(echo "$url" | tr -d '[:space:]')"
  if [ -d "$dir/.git" ]; then
    echo "已存在 $dir"
  else
    git clone -q "$url" "$dir" && echo "clone $dir"
  fi
  if [ -n "$branch" ]; then
    git -C "$dir" switch -q "$branch" 2>/dev/null || git -C "$dir" switch -q -c "$branch"
    echo "  $dir -> $branch"
  fi
done < repos.yaml
