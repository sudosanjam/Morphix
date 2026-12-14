#!/data/data/com.termux/files/usr/bin/bash
set -e
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"

pkg update -y && pkg install -y python git ffmpeg
if [ ! -d "/storage/emulated/0" ]; then
    echo "[INFO] Run 'termux-setup-storage' to grant access to /storage/emulated/0."
fi

if [ ! -f ".venv/bin/python" ]; then
    python -m venv .venv
fi

.venv/bin/pip install "pip>=23.0,<25" --quiet --disable-pip-version-check
.venv/bin/pip install -r requirements.txt --disable-pip-version-check
echo "[OK] Morphix Termux setup complete. Run ./install/termux/start_termux.sh"
