#!/usr/bin/env bash
set -e
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"

if ! command -v python3 >/dev/null 2>&1; then
    echo "[ERROR] python3 (>= 3.10) is required."
    exit 1
fi

if [ ! -f ".venv/bin/python" ]; then
    python3 -m venv .venv
fi

.venv/bin/pip install "pip>=23.0,<25" --quiet --disable-pip-version-check
.venv/bin/pip install -r requirements.txt --disable-pip-version-check
echo "[OK] Morphix Linux setup complete. Run ./install/linux/start.sh"
