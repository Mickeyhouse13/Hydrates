#!/usr/bin/env bash
# Start the MH-100 dashboard (backend + frontend dev servers).
# Usage: ./scripts/run-dashboard.sh [--mode SIMULATION|REPLAY|LIVE]
set -euo pipefail
cd "$(dirname "$0")/.."

MODE="${2:-SIMULATION}"

echo "=== MH-100 Laboratory Monitoring Dashboard ==="
echo "Mode: $MODE"
echo ""

# Generate demo replay data if missing
if [ ! -d "backend/replay_data" ]; then
  echo "Generating demo replay data..."
  PYTHONPATH=src python backend/mh100_app/fixtures/generate_demo.py
fi

# Start backend
echo "Starting backend on http://127.0.0.1:8000 ..."
PYTHONPATH=src MH100_MODE="$MODE" uvicorn mh100_app.main:app \
  --host 127.0.0.1 --port 8000 --reload &
BACKEND_PID=$!

# Start frontend
echo "Starting frontend on http://127.0.0.1:5173 ..."
cd frontend
npm run dev &
FRONTEND_PID=$!

cd ..

trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM

echo ""
echo "Dashboard ready:"
echo "  Frontend: http://127.0.0.1:5173"
echo "  Backend:  http://127.0.0.1:8000"
echo "  API docs: http://127.0.0.1:8000/docs"
echo ""
echo "Press Ctrl+C to stop."
wait
