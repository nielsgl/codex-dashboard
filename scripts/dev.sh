#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

BACKEND_HOST="127.0.0.1"
BACKEND_PORT="18731"
FRONTEND_HOST="127.0.0.1"
FRONTEND_PORT="5173"

BACKEND_PID=""
FRONTEND_PID=""

usage() {
  cat <<'USAGE'
Usage: scripts/dev.sh <mode>

Modes:
  all        Run backend and frontend together
  both       Alias for "all"
  backend    Run backend only
  frontend   Run frontend only
USAGE
}

require_cmd() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Missing required command: ${cmd}" >&2
    exit 127
  fi
}

cleanup_children() {
  local pid
  for pid in "$BACKEND_PID" "$FRONTEND_PID"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" >/dev/null 2>&1; then
      kill "$pid" >/dev/null 2>&1 || true
    fi
  done
  wait >/dev/null 2>&1 || true
}

on_signal() {
  echo "Stopping services..."
  cleanup_children
  exit 130
}

run_backend_only() {
  require_cmd uv
  echo "Starting backend: http://${BACKEND_HOST}:${BACKEND_PORT}"
  cd "${REPO_ROOT}/backend"
  exec uv run uvicorn codex_dashboard_backend.main:app --host "${BACKEND_HOST}" --port "${BACKEND_PORT}" --reload
}

run_frontend_only() {
  require_cmd npm
  echo "Starting frontend: http://${FRONTEND_HOST}:${FRONTEND_PORT}"
  cd "${REPO_ROOT}/frontend"
  exec npm run dev -- --host "${FRONTEND_HOST}" --port "${FRONTEND_PORT}"
}

run_both() {
  require_cmd uv
  require_cmd npm

  trap on_signal INT TERM

  echo "Starting backend and frontend..."
  echo "Backend URL:  http://${BACKEND_HOST}:${BACKEND_PORT}"
  echo "Frontend URL: http://${FRONTEND_HOST}:${FRONTEND_PORT}"

  (
    cd "${REPO_ROOT}/backend"
    exec uv run uvicorn codex_dashboard_backend.main:app --host "${BACKEND_HOST}" --port "${BACKEND_PORT}" --reload
  ) &
  BACKEND_PID="$!"
  echo "Backend PID: ${BACKEND_PID}"

  (
    cd "${REPO_ROOT}/frontend"
    exec npm run dev -- --host "${FRONTEND_HOST}" --port "${FRONTEND_PORT}"
  ) &
  FRONTEND_PID="$!"
  echo "Frontend PID: ${FRONTEND_PID}"

  exit_code=1
  while true; do
    backend_alive=1
    frontend_alive=1

    if ! kill -0 "$BACKEND_PID" >/dev/null 2>&1; then
      backend_alive=0
      set +e
      wait "$BACKEND_PID"
      exit_code=$?
      set -e
    fi

    if ! kill -0 "$FRONTEND_PID" >/dev/null 2>&1; then
      frontend_alive=0
      set +e
      wait "$FRONTEND_PID"
      exit_code=$?
      set -e
    fi

    if [[ "$backend_alive" -eq 0 || "$frontend_alive" -eq 0 ]]; then
      break
    fi

    sleep 0.2
  done

  if [[ "$backend_alive" -eq 0 && "$frontend_alive" -eq 1 ]]; then
    echo "Backend exited. Stopping frontend..."
  elif [[ "$frontend_alive" -eq 0 && "$backend_alive" -eq 1 ]]; then
    echo "Frontend exited. Stopping backend..."
  else
    echo "Both services exited. Cleaning up..."
  fi

  cleanup_children

  if [[ "$exit_code" -eq 0 ]]; then
    exit 1
  fi
  exit "$exit_code"
}

case "$MODE" in
  all|both)
    run_both
    ;;
  backend)
    run_backend_only
    ;;
  frontend)
    run_frontend_only
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
