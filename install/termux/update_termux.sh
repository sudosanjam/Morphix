#!/data/data/com.termux/files/usr/bin/bash
set -e
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"

if [ -n "$(git status --porcelain)" ]; then
    echo "[ABORT] Uncommitted local changes detected. Commit or stash before updating."
    exit 1
fi

PRE_SHA="$(git rev-parse HEAD)"
git pull --ff-only origin main

if [ -f "package.json" ] && git diff --name-only "${PRE_SHA}" HEAD | grep -qE "^(app/web|package)"; then
    npm ci && npm run build
fi

.venv/bin/pip install -r requirements.txt --disable-pip-version-check
echo "[OK] Morphix Termux updated."
