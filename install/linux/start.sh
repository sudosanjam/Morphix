#!/usr/bin/env bash
set -e
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PID_FILE="${ROOT_DIR}/.morphix.pid"
cd "${ROOT_DIR}"

if [ -f "${PID_FILE}" ] && kill -0 "$(cat "${PID_FILE}")" 2>/dev/null; then
    echo "[INFO] Morphix is already running (PID $(cat "${PID_FILE}")) on http://127.0.0.1:7474"
    exit 0
fi

nohup "${ROOT_DIR}/.venv/bin/python" -m app.cli.main serve --host 127.0.0.1 --port 7474 --no-open-browser > "${ROOT_DIR}/morphix.log" 2>&1 &
echo $! > "${PID_FILE}"
echo "[OK] Morphix started (PID $!) at http://127.0.0.1:7474"
