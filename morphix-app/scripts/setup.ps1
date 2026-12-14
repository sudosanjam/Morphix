param(
    [switch]$DesktopShortcut,
    [switch]$StartMenuShortcut,
    [switch]$StartupShortcut
)

$ErrorActionPreference = "Continue"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RootDir

function Refresh-Path {
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [System.Environment]::GetEnvironmentVariable("Path", "User")
}

Write-Output "[STEP:10] Checking Python 3.10+..."
$PythonCmd = $null
foreach ($c in @("python", "py", "python3")) {
    if (Get-Command $c -ErrorAction SilentlyContinue) {
        $ver = & $c -c "import sys; print(1 if sys.version_info >= (3, 10) else 0)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $ver -eq "1") {
            $PythonCmd = $c
            break
        }
    }
}

if (-not $PythonCmd) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Output "[INFO] Installing Python 3.11 via winget..."
        winget install --id Python.Python.3.11 -e --source winget --accept-package-agreements --accept-source-agreements
        Refresh-Path
        $PythonCmd = "python"
    } else {
        Write-Output "[ERROR] Python 3.10+ not found and winget unavailable."
        exit 1
    }
}

Write-Output "[STEP:30] Setting up virtual environment (.venv)..."
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    & $PythonCmd -m venv ".venv"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPython)) {
        Write-Output "[ERROR] Failed to create virtual environment."
        exit 1
    }
}

Write-Output "[STEP:55] Installing Python dependencies..."
& $VenvPython -m pip install "pip>=23.0,<25" --quiet --disable-pip-version-check
if ($LASTEXITCODE -ne 0) {
    Write-Output "[WARNING] pip pin returned non-zero; continuing..."
}
& $VenvPython -m pip install -r "requirements.txt" --disable-pip-version-check
if ($LASTEXITCODE -ne 0) {
    Write-Output "[ERROR] Failed to install requirements.txt."
    exit 1
}

Write-Output "[STEP:75] Compiling Windows launchers..."
$CscCandidates = @(
    "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    "C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe"
)
$CscExe = $CscCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($CscExe) {
    $RunSrc = Join-Path $RootDir "morphix-app\launchers\RunLauncher.cs"
    $RunIco = Join-Path $RootDir "morphix-app\assets\icons\morphix.ico"
    $RunOut = Join-Path $RootDir "morphix.exe"
    & $CscExe /nologo /optimize+ "/win32icon:$RunIco" "/out:$RunOut" /target:exe $RunSrc
    if ($LASTEXITCODE -ne 0) { exit 1 }

    $UpdSrc = Join-Path $RootDir "morphix-app\launchers\UpdateLauncher.cs"
    $UpdIco = Join-Path $RootDir "morphix-app\assets\icons\update.ico"
    $UpdOut = Join-Path $RootDir "update.exe"
    & $CscExe /nologo /optimize+ "/win32icon:$UpdIco" "/out:$UpdOut" /target:exe $UpdSrc
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

Write-Output "[STEP:90] Creating shortcuts..."
$TargetExe = Join-Path $RootDir "morphix.exe"
$IconPath = Join-Path $RootDir "morphix-app\assets\icons\morphix.ico"
$WshShell = New-Object -ComObject WScript.Shell

function New-MorphixShortcut([string]$ShortcutPath) {
    $sc = $WshShell.CreateShortcut($ShortcutPath)
    $sc.TargetPath = $TargetExe
    $sc.WorkingDirectory = $RootDir
    $sc.IconLocation = $IconPath
    $sc.Description = "Morphix - Universal Offline File Converter"
    $sc.Save()
}

if ($DesktopShortcut) {
    $Desktop = [Environment]::GetFolderPath("Desktop")
    New-MorphixShortcut (Join-Path $Desktop "Morphix.lnk")
}
if ($StartMenuShortcut) {
    $Programs = Join-Path ([Environment]::GetFolderPath("Programs")) "Morphix"
    New-Item -ItemType Directory -Force -Path $Programs | Out-Null
    New-MorphixShortcut (Join-Path $Programs "Morphix.lnk")
}
if ($StartupShortcut) {
    $Startup = [Environment]::GetFolderPath("Startup")
    New-MorphixShortcut (Join-Path $Startup "Morphix.lnk")
}

Write-Output "[STEP:100] Setup complete."
exit 0
