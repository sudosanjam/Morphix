#!/data/data/com.termux/files/usr/bin/bash
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PID_FILE="${ROOT_DIR}/.morphix.pid"

if [ -f "${PID_FILE}" ]; then
    PID="$(cat "${PID_FILE}")"
    kill "${PID}" 2>/dev/null || true
    rm -f "${PID_FILE}"
    echo "[OK] Stopped Morphix (PID ${PID})."
else
    echo "[INFO] Morphix is not running."
fi
