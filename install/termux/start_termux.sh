#!/data/data/com.termux/files/usr/bin/bash
set -e
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PID_FILE="${ROOT_DIR}/.morphix.pid"
cd "${ROOT_DIR}"

if "${ROOT_DIR}/.venv/bin/python" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7474/api/health', timeout=1)" 2>/dev/null; then
    echo "[INFO] Morphix is already running on http://127.0.0.1:7474"
    exit 0
fi

nohup "${ROOT_DIR}/.venv/bin/python" -m app.cli.main serve --host 127.0.0.1 --port 7474 --no-open-browser > "${ROOT_DIR}/morphix.log" 2>&1 &
echo $! > "${PID_FILE}"
echo "[OK] Morphix started (PID $!) at http://127.0.0.1:7474"
