# OmniLocal AI - Supervisor (ridondanza del watchdog)
# Il watchdog (omnilocal_watchdog.ps1) riavvia il server; questo supervisor tiene in vita
# il watchdog stesso. Entrambi partono a ogni logon via shortcut in Startup:
# se un processo muore, l'altro lo riavvia entro 60s. Nessun privilegio admin richiesto.

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$watchdog = Join-Path $repoRoot "omnilocal_watchdog.ps1"
$logFile = Join-Path $repoRoot "backend\watchdog.log"

function Write-SupLog($msg) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    "$ts $msg" | Out-File -FilePath $logFile -Append -Encoding utf8
}

Write-SupLog "[supervisor] Supervisor avviato (PID: $PID)."

while ($true) {
    try {
        $daemon = Get-CimInstance Win32_Process | Where-Object {
            $_.Name -eq "powershell.exe" -and
            $_.CommandLine -match "omnilocal_watchdog\.ps1" -and
            $_.CommandLine -match "-File"
        }
        if (-not $daemon) {
            Write-SupLog "[supervisor] Watchdog daemon assente: lo riavvio..."
            $silentVbs = Join-Path $repoRoot "omnilocal_watchdog_silent.vbs"
            if (Test-Path $silentVbs) {
                Start-Process wscript.exe `
                    -ArgumentList "//B `"$silentVbs`"" `
                    -WindowStyle Hidden
            } else {
                Start-Process powershell.exe `
                    -ArgumentList "-NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$watchdog`"" `
                    -WindowStyle Hidden
            }
        }
    } catch {
        Write-SupLog "[supervisor] Eccezione ciclo: $_"
    }
    Start-Sleep -Seconds 60
}