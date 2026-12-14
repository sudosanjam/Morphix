#!/usr/bin/env bash
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PID_FILE="${ROOT_DIR}/.morphix.pid"

if [ ! -f "${PID_FILE}" ]; then
    echo "[INFO] Morphix is not running."
    exit 0
fi

PID="$(cat "${PID_FILE}")"
if kill -0 "${PID}" 2>/dev/null; then
    kill "${PID}" && rm -f "${PID_FILE}"
    echo "[OK] Stopped Morphix (PID ${PID})."
else
    rm -f "${PID_FILE}"
    echo "[INFO] Stale PID file removed."
fi
