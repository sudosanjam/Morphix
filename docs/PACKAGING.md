# Morphix Packaging & Installation Guide

Morphix is a 100% offline, local-only file conversion suite. This document describes the canonical installation, launch, update, and build workflows for Windows and Linux.

---

## Windows

Morphix supports two distinct Windows distribution paths:

### 1. Git-Clone / Source Distribution (Recommended for quick local setup)
- **Install:** Double-click `Setup.exe` (or run `packaging/windows/scripts/windows_install.bat`).
  - Detects Python 3.10+, creates an isolated `.venv`, installs pinned `pip` and `requirements.txt`, and creates a Desktop shortcut.
- **Launch:** Double-click `Morphix.exe` (or `packaging/windows/scripts/run_morphix.bat`).
  - Checks if Morphix is already listening on `127.0.0.1:7474` via `/api/health`. If another application occupies the port, it reports a clear error.
- **Update:** Double-click `Update.exe` (or `packaging/windows/scripts/update.bat`).
  - Pulls latest changes if `.git` and `git` are present, then syncs `requirements.txt`. Works gracefully without git on ZIP downloads.
- **Uninstall:** Delete the repository folder. User data (config/history/presets) in `%APPDATA%\Morphix` is preserved unless explicitly deleted.

### 2. Standalone Binary Installer (End-User Release)
- **Install:** Run `Morphix-Setup.exe` (built with PyInstaller + Inno Setup).
  - Installs per-user to `%LOCALAPPDATA%\Programs\Morphix` without requiring administrator privileges.
- **Launch:** Use the Start Menu or Desktop shortcut (`morphix.exe`).
- **Uninstall:** Use Windows *Add or Remove Programs*.

### Building Windows Artifacts (Maintainers)
- **Rebuild C# Wrappers (`Setup.exe`, `Morphix.exe`, `Update.exe`):**
  ```powershell
  python packaging/windows/build_executables.py
  ```
  Requires .NET Framework 4.0 `csc.exe`.
- **Build PyInstaller + Inno Setup Installer (`dist/Morphix-Setup.exe`):**
  ```powershell
  python packaging/windows/build_windows_installer.py
  ```

---

## Linux

### 1. Git-Clone / In-Place Setup (Canonical)
- **Install:**
  ```bash
  chmod +x packaging/linux/linux_install.sh
  ./packaging/linux/linux_install.sh
  ```
  Creates `.venv` in the repository root, registers `~/.local/bin/morphix`, and creates `~/.local/share/applications/morphix.desktop`. No `sudo` required.
- **Launch:** Run `morphix serve` (or `./packaging/linux/run_morphix.sh`).
- **Uninstall:**
  ```bash
  ./packaging/linux/uninstall.sh
  ```
  Removes `~/.local/bin/morphix`, desktop entry, and prompts before removing `.venv` or `~/.config/morphix`.

### 2. Offline Tarball Bundle
- **Build Bundle (on Linux):**
  ```bash
  python3 packaging/linux/create_offline_bundle.py
  ```
  Produces `dist/morphix-v1.0.0-linux-offline.tar.gz`.
- **Install from Bundle:**
  ```bash
  tar -xzf morphix-v1.0.0-linux-offline.tar.gz
  cd morphix
  chmod +x install.sh
  ./install.sh
  ```
