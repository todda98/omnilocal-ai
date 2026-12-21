<#
.SYNOPSIS
    Installa OmniLocal AI su Windows 10/11 x64 da una release GitHub.

.DESCRIPTION
    Scarica il bundle Windows e OmniLocal.exe, verifica SHA256SUMS, estrae in
    %LOCALAPPDATA%\OmniLocal, crea l'ambiente Python e la scorciatoia Start Menu.
    Non esegue script remoti e non usa Invoke-Expression.

.PARAMETER Version
    Tag della release (es. v2.9.0) oppure "latest" (default).

.PARAMETER InstallDir
    Cartella di installazione. Default: %LOCALAPPDATA%\OmniLocal.
#>
[CmdletBinding()]
param(
    [string]$Version = "latest",
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "OmniLocal")
)

$ErrorActionPreference = "Stop"
$Repo = "todda98/omnilocal-ai"
$ApiBase = "https://api.github.com/repos/$Repo"
$WebView2Bootstrapper = "https://developer.microsoft.com/microsoft-edge/webview2/"
$PythonDownload = "https://www.python.org/downloads/windows/"

function Get-Release {
    param([string]$RequestedVersion)
    $headers = @{ "User-Agent" = "OmniLocal-installer"; "Accept" = "application/vnd.github+json" }
    if ($RequestedVersion -eq "latest") {
        return Invoke-RestMethod -Uri "$ApiBase/releases/latest" -Headers $headers
    }
    $tag = if ($RequestedVersion -match '^v') { $RequestedVersion } else { "v$RequestedVersion" }
    return Invoke-RestMethod -Uri "$ApiBase/releases/tags/$tag" -Headers $headers
}

function Get-RequiredAsset {
    param($Release, [string]$Name, [string]$Pattern = "")
    if ($Pattern) {
        $asset = $Release.assets | Where-Object { $_.name -like $Pattern } | Select-Object -First 1
    } else {
        $asset = $Release.assets | Where-Object { $_.name -eq $Name } | Select-Object -First 1
    }
    if (-not $asset) {
        $wanted = if ($Pattern) { $Pattern } else { $Name }
        throw "Asset '$wanted' non trovato nella release $($Release.tag_name)."
    }
    return $asset
}

function Save-ReleaseAsset {
    param($Asset, [string]$Destination)
    $headers = @{ "User-Agent" = "OmniLocal-installer" }
    Invoke-WebRequest -Uri $Asset.browser_download_url -Headers $headers -OutFile $Destination -UseBasicParsing
}

function Read-Checksums {
    param([string]$Path)
    $map = @{}
    foreach ($line in Get-Content -LiteralPath $Path) {
        if ($line -match '^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$') {
            $map[$Matches[2].Trim()] = $Matches[1].ToLowerInvariant()
        }
    }
    return $map
}

function Assert-Sha256 {
    param([string]$Path, [string]$FileName, [hashtable]$Checksums)
    if (-not $Checksums.ContainsKey($FileName)) {
        throw "SHA256SUMS non contiene una voce per $FileName."
    }
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    $expected = $Checksums[$FileName]
    if ($actual -ne $expected) {
        throw "Hash non valido per $FileName. Atteso $expected, ottenuto $actual."
    }
    Write-Host "SHA256 verificato: $FileName"
}

function Test-WebView2Installed {
    $guid = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    $keys = @(
        "HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\$guid",
        "HKLM:\SOFTWARE\Microsoft\EdgeUpdate\Clients\$guid",
        "HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients\$guid"
    )
    foreach ($key in $keys) {
        if (Test-Path $key) {
            $pv = (Get-ItemProperty -Path $key -ErrorAction SilentlyContinue).pv
            if ($pv -and $pv -ne "0.0.0.0") { return $true }
        }
    }
    try {
        if (Get-AppxPackage -Name "Microsoft.Win32WebView2" -ErrorAction SilentlyContinue) {
            return $true
        }
    } catch {
        # Get-AppxPackage puo' non essere disponibile in ambienti ridotti.
    }
    return $false
}

function Resolve-Python312 {
    $candidates = @(
        @{ Name = "py"; Args = @("-3.12") },
        @{ Name = "python"; Args = @() },
        @{ Name = "python3"; Args = @() }
    )
    foreach ($candidate in $candidates) {
        $cmd = Get-Command $candidate.Name -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        try {
            $version = & $cmd.Source @($candidate.Args) -c "import sys; print(sys.version_info[0]*100 + sys.version_info[1])" 2>$null
            if ($LASTEXITCODE -eq 0 -and $version) {
                $num = [int]($version | Select-Object -First 1)
                if ($num -ge 312) {
                    return @{ Exe = $cmd.Source; Args = $candidate.Args; Version = $num }
                }
            }
        } catch {
            # Prova il prossimo interprete.
        }
    }
    return $null
}

try {
    if (-not [Environment]::Is64BitOperatingSystem) {
        throw "OmniLocal AI richiede Windows x64."
    }
    $os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
    if (-not $os -or $os.Caption -notmatch "Windows 10|Windows 11") {
        throw "OmniLocal AI richiede Windows 10 o Windows 11."
    }

    Write-Host "Verifica WebView2 Runtime..."
    if (-not (Test-WebView2Installed)) {
        throw "WebView2 Runtime non trovato. Installalo dal bootstrapper Evergreen: $WebView2Bootstrapper (poi riesegui questo script)."
    }

    $python = Resolve-Python312
    if (-not $python) {
        throw "Python 3.12 o superiore non trovato. Installalo da $PythonDownload (seleziona 'Add python.exe to PATH') e riesegui questo script."
    }
    Write-Host "Python rilevato: versione $($python.Version)"

    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Write-Host "Recupero la release $Version..."
    $release = Get-Release -RequestedVersion $Version
    $tag = $release.tag_name
    Write-Host "Release selezionata: $tag"

    $exeAsset = Get-RequiredAsset -Release $release -Name "OmniLocal.exe"
    $zipAsset = Get-RequiredAsset -Release $release -Pattern "omnilocal-ai-*-windows.zip"
    $sumsAsset = Get-RequiredAsset -Release $release -Name "SHA256SUMS"

    $tempDir = Join-Path ([IO.Path]::GetTempPath()) ("omnilocal-install-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $tempDir | Out-Null
    try {
        $sumsPath = Join-Path $tempDir "SHA256SUMS"
        $exePath = Join-Path $tempDir "OmniLocal.exe"
        $zipPath = Join-Path $tempDir $zipAsset.name

        Save-ReleaseAsset -Asset $sumsAsset -Destination $sumsPath
        Save-ReleaseAsset -Asset $exeAsset -Destination $exePath
        Save-ReleaseAsset -Asset $zipAsset -Destination $zipPath

        $checksums = Read-Checksums -Path $sumsPath
        Assert-Sha256 -Path $exePath -FileName $exeAsset.name -Checksums $checksums
        Assert-Sha256 -Path $zipPath -FileName $zipAsset.name -Checksums $checksums

        Write-Host "Installo in $InstallDir..."
        New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
        Expand-Archive -LiteralPath $zipPath -DestinationPath $InstallDir -Force

        $backendMain = Join-Path $InstallDir "backend\main.py"
        if (-not (Test-Path -LiteralPath $backendMain)) {
            throw "Bundle non valido: backend\main.py non trovato dopo l'estrazione."
        }
        Copy-Item -LiteralPath $exePath -Destination (Join-Path $InstallDir "OmniLocal.exe") -Force
        New-Item -ItemType Directory -Force -Path (Join-Path $InstallDir "models\llm") | Out-Null

        $venvDir = Join-Path $InstallDir ".venv"
        $venvPython = Join-Path $venvDir "Scripts\python.exe"
        if (-not (Test-Path -LiteralPath $venvPython)) {
            Write-Host "Creo il virtualenv Python..."
            & $python.Exe @($python.Args) -m venv $venvDir
            if ($LASTEXITCODE -ne 0) { throw "Creazione del virtualenv fallita." }
        }

        $requirements = Join-Path $InstallDir "backend\requirements.lock"
        if (-not (Test-Path -LiteralPath $requirements)) {
            $requirements = Join-Path $InstallDir "backend\requirements.txt"
        }
        if (-not (Test-Path -LiteralPath $requirements)) {
            throw "File requirements non trovato nel bundle."
        }
        Write-Host "Installo le dipendenze Python (richiede connessione a PyPI)..."
        & $venvPython -m pip install --upgrade pip
        if ($LASTEXITCODE -ne 0) { throw "Aggiornamento di pip fallito." }
        if ($requirements -like "*requirements.lock") {
            & $venvPython -m pip install --require-hashes -r $requirements
        } else {
            & $venvPython -m pip install -r $requirements
        }
        if ($LASTEXITCODE -ne 0) { throw "Installazione delle dipendenze Python fallita." }

        $startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
        New-Item -ItemType Directory -Force -Path $startMenu | Out-Null
        $shortcutPath = Join-Path $startMenu "OmniLocal AI.lnk"
        $targetExe = Join-Path $InstallDir "OmniLocal.exe"
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($shortcutPath)
        $shortcut.TargetPath = $targetExe
        $shortcut.WorkingDirectory = $InstallDir
        $shortcut.IconLocation = "$targetExe,0"
        $shortcut.Description = "OmniLocal AI"
        $shortcut.Save()

        Write-Host ""
        Write-Host "Installazione completata." -ForegroundColor Green
        Write-Host "Avvio: scorciatoia 'OmniLocal AI' nel menu Start oppure $targetExe"
        Write-Host "Log desktop/backend: $env:LOCALAPPDATA\OmniLocalDesktop\backend_desktop.log"
        Write-Host "Configurazione e dati: $InstallDir\backend\config.json, media e app_data.db"
        Write-Host "Per disinstallare: chiudi OmniLocal, elimina la cartella $InstallDir e la scorciatoia Start Menu."
    } finally {
        Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
} catch {
    Write-Host ""
    Write-Host "ERRORE: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Installazione interrotta. Risolvi il problema e riesegui install.ps1."
    exit 1
}
