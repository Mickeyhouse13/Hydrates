#!/usr/bin/env bash
# Run all MH-100 dashboard tests (backend + frontend + existing suite).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== MH-100 Dashboard Test Suite ==="
echo ""

echo "--- Backend tests (pytest) ---"
PYTHONPATH=src python -m pytest backend/tests/ -v
echo ""

echo "--- Frontend tests (vitest) ---"
cd frontend && npx vitest run && cd ..
echo ""

echo "--- Existing project tests ---"
PYTHONPATH=src python -m pytest tests/ -q
echo ""

echo "=== All tests complete ==="
