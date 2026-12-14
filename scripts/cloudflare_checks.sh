#!/usr/bin/env bash
# The tests Cloudflare runs on every branch except main (scripts/build_pages.sh hands over to this file). Nothing is deployed.
# Covers: frontend types, build, unit tests and lint; backend tests; the stage purge logic (Python, and C++ where g++ exists).
# Does NOT cover: the browser tests, the physics/CAD tests and gates, and the full firmware sketch build (.github/workflows/tests.yml).
# Frontend and backend run side by side to stay inside Cloudflare's 20 minute build limit.
set -uo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

frontend() {
  set -e
  cd frontend
  npm ci
  npm run build
  npx vitest run --testTimeout=30000
  npm run lint
}

backend() {
  set -e
  python3 -m venv "$work/uv" 2>/dev/null || python -m venv "$work/uv"      # uv brings Python 3.12, the version the lab uses
  local uv="$work/uv/bin/uv"; [ -d "$work/uv/Scripts" ] && uv="$work/uv/Scripts/uv"
  "$(dirname "$uv")/python" -m pip install -q uv
  "$uv" venv -q --python 3.12 "$work/py"
  local py="$work/py/bin/python"; [ -d "$work/py/Scripts" ] && py="$work/py/Scripts/python.exe"
  "$uv" pip install -q --python "$py" -e . -r backend/requirements.txt
  "$py" -m pytest backend/tests tests/test_protocols.py firmware/stage_purge/test -q -p no:cacheprovider -W ignore
  if command -v g++ >/dev/null; then
    (cd firmware/stage_purge/test && g++ -std=c++17 -Wall -Wextra -Werror -o "$work/vector_runner" ../purge_logic.cpp vector_runner.cpp && "$work/vector_runner")
  else
    echo "g++ not found: the firmware's C++ logic was NOT checked"
  fi
}

(frontend) > "$work/frontend.log" 2>&1 & fp=$!
(backend) > "$work/backend.log" 2>&1 & bp=$!
wait "$fp"; f=$?
echo "===== frontend (exit $f)"; tail -n 80 "$work/frontend.log"
wait "$bp"; b=$?
echo "===== backend and stage purge (exit $b)"; tail -n 150 "$work/backend.log"
echo "===== NOT run here: browser tests, physics/CAD tests, full firmware sketch"
[ "$f" -eq 0 ] && [ "$b" -eq 0 ]
