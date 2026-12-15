#!/bin/bash
# All checks that need no database, with short output: a few lines per check, more only if it failed.
#
#   scripts/check.sh        everything
#   scripts/check.sh py     Pyright, ruff check, lint-imports, pytest without the database tests
#   scripts/check.sh web    npm run check, npm run build
#
# Goes on after a failed check and ends with 1 if any of them failed.
# The database tests need Docker and are not included: pytest -m db
# Expects the virtual environment next to the repository (../.venv).

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd) || exit 2
# Without "..": Python 3.15 warns if the path of its virtual environment is not the plain one
venv_bin=$(dirname "$repo")/.venv/bin
failed=0

# run <name> <lines to show if it passed> <command...>
run() {
  local name=$1 lines=$2 output
  shift 2
  if output=$("$@" 2>&1); then
    echo "ok      $name"
    tail -n "$lines" <<<"$output"
  else
    echo "FAILED  $name"
    tail -n 60 <<<"$output"
    failed=1
  fi
}

part=${1:-all}
case $part in
  all | py | web) ;;
  *)
    echo "Usage: scripts/check.sh [py|web]" >&2
    exit 2
    ;;
esac

if [ "$part" != web ]; then
  cd "$repo" || exit 2
  run "pyright" 1 "$venv_bin/pyright" --pythonpath "$venv_bin/python"
  run "ruff check" 1 "$venv_bin/ruff" check
  run "lint-imports" 1 "$venv_bin/lint-imports"
  run "pytest -m 'not db'" 1 "$venv_bin/python" -m pytest -m "not db" -q
fi

if [ "$part" != py ]; then
  cd "$repo/frontend" || exit 2
  run "npm run check" 4 npm run check
  run "npm run build" 1 npm run build
fi

exit "$failed"
