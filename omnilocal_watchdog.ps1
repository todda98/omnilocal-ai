# OmniLocal AI - 24/7 Persistent Background Watchdog
# Mantiene attivo OmniLocal AI Studio (FastAPI + llama-server) dinamicamente su qualsiasi host

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Join-Path $repoRoot "backend"
$logFile = Join-Path $projectRoot "watchdog.log"
$outLog = Join-Path $projectRoot "server.log"
$errLog = Join-Path $projectRoot "server.err"

$pythonCandidates = @(
    (Join-Path $repoRoot ".venv\Scripts\pythonw.exe"),
    (Join-Path $repoRoot ".venv\Scripts\python.exe"),
    (Join-Path $repoRoot "venv\Scripts\pythonw.exe"),
    (Join-Path $repoRoot "venv\Scripts\python.exe"),
    (Join-Path $repoRoot "engines\media_venv\Scripts\pythonw.exe"),
    (Join-Path $repoRoot "engines\media_venv\Scripts\python.exe")
)
$pythonExe = $pythonCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $pythonExe) {
    $pythonExe = "pythonw"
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

function Test-Http {
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/status" -TimeoutSec 6 -UseBasicParsing
        return $r.StatusCode -eq 200
    } catch {
        return $false
    }
}

$script:HttpFailCount = 0
function Check-OmniLocal {
    $port8000Ok = Test-Port 8000
    $httpOk = $false
    if ($port8000Ok) { $httpOk = Test-Http }

    if ($port8000Ok -and $httpOk) {
        $script:HttpFailCount = 0
        return
    }

    $uvicornProcs = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'main:app|run_server\.py' }

    if ($port8000Ok) {
        # Porta aperta ma HTTP morto = server in hang: dopo 3 tentativi consecutivi riavvia.
        $script:HttpFailCount++
        Write-Log "[watchdog] Porta 8000 aperta ma HTTP non risponde ($script:HttpFailCount/3): possibile hang."
        if ($script:HttpFailCount -lt 3) { return }
        Write-Log "[watchdog] Hang confermato: termino processi orfani e riavvio il server."
    } else {
        $script:HttpFailCount = 0
    }

    if ($uvicornProcs) {
        Write-Log "[watchdog] Port 8000 non risponde ma il processo esiste -> terminazione vecchi processi orfani..."
        foreach ($p in $uvicornProcs) {
            Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        }
        Start-Sleep -Seconds 2
    }

    Write-Log "[watchdog] Avvio OmniLocal Server (run_server.py, con guard token) con $pythonExe..."
    Start-Process -FilePath $pythonExe `
        -ArgumentList @("run_server.py", "--host", "0.0.0.0", "--port", "8000") `
        -WorkingDirectory $projectRoot `
        -RedirectStandardOutput $outLog `
        -RedirectStandardError $errLog `
        -WindowStyle Hidden
    Write-Log "[watchdog] OmniLocal Server avviato con successo in background."
}

$existing = Get-CimInstance Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and
    $_.CommandLine -match '-File\s+["'']?[^"'']*omnilocal_watchdog\.ps1'
}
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
