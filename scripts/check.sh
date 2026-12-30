#!/bin/bash
# Runs every check of a commit at the same time and shows the output of those that failed.
cd "$(dirname "$0")/.." || exit 1
output=$(mktemp -d)
trap 'rm -rf "$output"' EXIT
export PYTHONUTF8=1

declare -A checks=(
  [lint]="ruff check ."
  [format]="ruff format --check ."
  [types]="mypy"
  [modules]="lint-imports"
  [tests]="python -m pytest -n ${TEST_PROCESSES:-4}"
)
if [ -d field/node_modules ]; then
  checks[field-types]="npm --prefix field run --silent types"
  checks[field-tests]="npm --prefix field test --silent"
fi

declare -A running
for name in "${!checks[@]}"; do
  ${checks[$name]} > "$output/$name" 2>&1 &
  running[$name]=$!
done

status=0
for name in "${!running[@]}"; do
  if wait "${running[$name]}"; then
    echo "ok      $name  $(grep -E '[0-9]+ passed' "$output/$name" | tail -n 1)"
  else
    status=1
    echo "FAILED  $name"
    tail -n "${LINES_SHOWN:-60}" "$output/$name"
  fi
done
exit $status
