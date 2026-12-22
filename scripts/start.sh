#!/usr/bin/env bash
# Terminal Financier - one-command local launch (Linux / macOS).
#   ./scripts/start.sh            build if needed, then serve everything on http://127.0.0.1:8000
#   ./scripts/start.sh --rebuild  force a fresh frontend build
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PORT="${TF_PORT:-8000}"
HOST="${TF_HOST:-127.0.0.1}"

command -v python3 >/dev/null || { echo "Python 3.11+ is required"; exit 1; }
command -v npm >/dev/null || { echo "Node.js 18+ (npm) is required"; exit 1; }

if [ ! -d backend/.venv ]; then
  echo "==> Creating Python virtualenv"
  if command -v uv >/dev/null; then uv venv -q backend/.venv; else python3 -m venv backend/.venv; fi
fi
REV="$(git rev-parse HEAD 2>/dev/null || true)"
BUILT_REV="$(cat frontend/dist/.build-rev 2>/dev/null || true)"
UPDATED=""; [ -n "$REV" ] && [ "$REV" != "$BUILT_REV" ] && UPDATED=1
if [ -n "$UPDATED" ] || ! backend/.venv/bin/python -c "import fastapi" 2>/dev/null; then
  echo "==> Installing backend dependencies"
  if command -v uv >/dev/null; then uv pip install -q --python backend/.venv/bin/python -e "backend[dev]";
  else backend/.venv/bin/pip install -q -e "backend[dev]"; fi
fi
if [ ! -d frontend/node_modules ] || [ frontend/package-lock.json -nt frontend/node_modules/.package-lock.json ]; then
  echo "==> Installing frontend dependencies"
  (cd frontend && npm ci --no-audit --no-fund)
fi
if [ ! -f frontend/dist/index.html ] || [ -n "$UPDATED" ] || [ "${1:-}" = "--rebuild" ]; then
  echo "==> Building frontend"
  (cd frontend && npm run -s build)
  [ -n "$REV" ] && printf '%s' "$REV" > frontend/dist/.build-rev
fi
[ -f .env ] || cp .env.example .env
echo "==> Terminal Financier on http://$HOST:$PORT  (Ctrl+C to stop)"
( sleep 2; (command -v xdg-open >/dev/null && xdg-open "http://$HOST:$PORT") || (command -v open >/dev/null && open "http://$HOST:$PORT") || true ) >/dev/null 2>&1 &
cd backend && exec .venv/bin/uvicorn app.main:app --host "$HOST" --port "$PORT"
