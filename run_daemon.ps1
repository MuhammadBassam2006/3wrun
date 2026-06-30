# Keeps 3wrun's Discord/Telegram bots running 24/7. Restarts the process if it
# crashes or exits. Runs under NSSM (LocalSystem), so it can't rely on the
# `py` launcher's per-user interpreter registration or HKCU env vars -- use the
# interpreter's full path and machine-scope (setx /M) secrets instead.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

# was hardcoded to a specific user's Python install path, now derived from
# the current user's profile dir, with a `py` launcher fallback
$python = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
if (-not (Test-Path $python)) { $python = "py" }

$env:THREEWRUN_DAEMON = "1"
$logDir = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logFile = Join-Path $logDir "daemon.log"

while ($true) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "[$ts] starting 3wrun" | Tee-Object -FilePath $logFile -Append
    & $python -c "from threewrun.cli import main; main()" 2>&1 | Tee-Object -FilePath $logFile -Append
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "[$ts] 3wrun exited, restarting in 10s" | Tee-Object -FilePath $logFile -Append
    Start-Sleep -Seconds 10
}
