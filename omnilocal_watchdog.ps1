# OmniLocal AI - 24/7 Persistent Background Watchdog
# Mantiene attivo OmniLocal AI Studio (FastAPI + llama-server) dinamicamente su qualsiasi host

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Join-Path $repoRoot "backend"
$logFile = Join-Path $projectRoot "watchdog.log"
$outLog = Join-Path $projectRoot "server.log"
$errLog = Join-Path $projectRoot "server.err"

$pythonCandidates = @(
    (Join-Path $repoRoot ".venv\Scripts\python.exe"),
    (Join-Path $repoRoot "venv\Scripts\python.exe"),
    (Join-Path $env:LOCALAPPDATA "Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe"),
    (Join-Path $env:USERPROFILE ".unsloth\studio\unsloth_studio\Scripts\python.exe")
)
$pythonExe = $pythonCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $pythonExe) {
    $pythonExe = "python"
}

function Write-Log($msg) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    "$ts $msg" | Out-File -FilePath $logFile -Append -Encoding utf8
}

function Test-Port($port) {
    try {
        $c = New-Object Net.Sockets.TcpClient
        $ar = $c.BeginConnect('127.0.0.1', $port, $null, $null)
        if ($ar.AsyncWaitHandle.WaitOne(1500)) {
            $c.EndConnect($ar)
            $c.Close()
            return $true
        }
        $c.Close()
    } catch {}
    return $false
}

function Check-OmniLocal {
    $port8000Ok = Test-Port 8000
    $uvicornProcs = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'main:app' }

    if (-not $port8000Ok) {
        if ($uvicornProcs) {
            Write-Log "[watchdog] Port 8000 non risponde ma il processo esiste -> terminazione vecchi processi orfani..."
            foreach ($p in $uvicornProcs) {
                Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
            }
            Start-Sleep -Seconds 2
        }

        Write-Log "[watchdog] Avvio OmniLocal Server (uvicorn main:app) con $pythonExe..."
        Start-Process -FilePath $pythonExe `
            -ArgumentList @("-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000") `
            -WorkingDirectory $projectRoot `
            -RedirectStandardOutput $outLog `
            -RedirectStandardError $errLog `
            -WindowStyle Hidden
        Write-Log "[watchdog] OmniLocal Server avviato con successo in background."
    }
}

$existing = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'omnilocal_watchdog\.ps1' -and $_.ProcessId -ne $PID }
if ($existing) {
    Write-Log "[watchdog] Istanza OmniLocal già attiva (PID $($existing.ProcessId)). Uscita per evitare duplicati."
    exit 0
}

Write-Log "[watchdog] OmniLocal Master Watchdog Daemon avviato (PID: $PID)."

while ($true) {
    try {
        Check-OmniLocal
    } catch {
        Write-Log "[watchdog] Eccezione ciclo OmniLocal: $_"
    }
    Start-Sleep -Seconds 30
}
