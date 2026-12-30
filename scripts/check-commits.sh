#!/bin/sh
# Applies the commit message hook to every commit of a range, for clones without the hook.
# Usage: scripts/check-commits.sh origin/main..HEAD
set -eu
message=$(mktemp)
trap 'rm -f "$message"' EXIT
for commit in $(git rev-list "$1"); do
  git log -1 --format=%B "$commit" > "$message"
  sh .githooks/commit-msg "$message" || { echo "Commit $commit" >&2; exit 1; }
done
