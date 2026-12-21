param(
    [string]$Version = "",
    [switch]$SkipSign
)

$ErrorActionPreference = 'Stop'
$DesktopDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $DesktopDir
$VenvDir = Join-Path $DesktopDir '.venv-desktop'
$Py = Join-Path $VenvDir 'Scripts\python.exe'

Write-Host '=== OmniLocal AI Desktop (.exe) Build ===' -ForegroundColor Cyan

$Version = $Version.Trim()
if ($Version -match '^[vV]') { $Version = $Version.Substring(1) }
if (-not $Version) {
    $git = Get-Command git -ErrorAction SilentlyContinue
    if ($git) {
        $tag = & git -C $RootDir describe --tags --abbrev=0 2>$null
        if ($LASTEXITCODE -eq 0 -and $tag) {
            $Version = ($tag -join '').Trim() -replace '^[vV]', ''
        }
    }
}
if (-not $Version) { $Version = '0.0.0-dev' }
$SafeVersion = $Version -replace "'", ''

function Resolve-SignTool {
    $cmd = Get-Command 'signtool.exe' -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $roots = @()
    if (${env:ProgramFiles(x86)}) { $roots += (Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin') }
    if ($env:ProgramFiles) { $roots += (Join-Path $env:ProgramFiles 'Windows Kits\10\bin') }
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        $candidate = Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^\d+\.\d+\.\d+\.\d+$' } |
            Sort-Object @{ Expression = { [version]$_.Name } } -Descending |
            ForEach-Object { Join-Path $_.FullName 'x64\signtool.exe' } |
            Where-Object { Test-Path -LiteralPath $_ } |
            Select-Object -First 1
        if ($candidate) { return $candidate }
    }
    return $null
}

function Invoke-DesktopSigning {
    param([string]$TargetExe)
    if ($SkipSign) {
        Write-Host 'Firma saltata (-SkipSign).' -ForegroundColor Yellow
        return
    }
    $pfxB64 = [string]$env:WINDOWS_CERT_PFX
    $pfxPassword = [string]$env:WINDOWS_CERT_PASSWORD
    if ([string]::IsNullOrWhiteSpace($pfxB64) -or [string]::IsNullOrWhiteSpace($pfxPassword)) {
        Write-Host 'Certificato non configurato: eseguibile non firmato (unsigned).' -ForegroundColor Yellow
        return
    }
    $signTool = Resolve-SignTool
    if (-not $signTool) {
        throw 'signtool.exe non trovato: installa Windows SDK o configura il runner con Windows Kits.'
    }
    $pfxPath = Join-Path ([System.IO.Path]::GetTempPath()) ('omnilocal-sign-' + [guid]::NewGuid().ToString('N') + '.pfx')
    try {
        $bytes = [Convert]::FromBase64String($pfxB64)
        [System.IO.File]::WriteAllBytes($pfxPath, $bytes)
        & $signTool sign /fd SHA256 /f $pfxPath /p $pfxPassword /tr 'http://timestamp.digicert.com' /td SHA256 $TargetExe
        if ($LASTEXITCODE -ne 0) { throw "signtool fallito con codice $LASTEXITCODE" }
        $sig = Get-AuthenticodeSignature -LiteralPath $TargetExe
        if ($sig.Status -ne 'Valid') {
            throw "Firma non valida dopo la firma: $($sig.Status) $($sig.StatusMessage)"
        }
        Write-Host ("Firma verificata: {0} (firmatario: {1})" -f $sig.Status, $sig.SignerCertificate.Subject) -ForegroundColor Green
    } finally {
        if (Test-Path -LiteralPath $pfxPath) {
            Remove-Item -LiteralPath $pfxPath -Force -ErrorAction SilentlyContinue
        }
    }
}

if (-not (Test-Path $Py)) {
    Write-Host 'Creating isolated .venv-desktop...'
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    if ($uv) {
        & $uv.Source venv $VenvDir
    } else {
        & python -m venv $VenvDir
    }
}

Write-Host 'Installing desktop build dependencies (pywebview, pystray, pillow, pyinstaller)...'
$uv = Get-Command uv -ErrorAction SilentlyContinue
if ($uv) {
    & $uv.Source pip install --python $Py -r (Join-Path $DesktopDir 'requirements-desktop.txt')
} else {
    & $Py -m pip install -r (Join-Path $DesktopDir 'requirements-desktop.txt')
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host 'Generating OmniLocal desktop icon (.ico + .png)...'
& $Py (Join-Path $DesktopDir 'generate_icon.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$IconPath = Join-Path $DesktopDir 'assets\omnilocal.ico'
$PngPath = Join-Path $DesktopDir 'assets\omnilocal.png'
$Entry = Join-Path $DesktopDir 'omnilocal_desktop.py'
$BuildDir = Join-Path $DesktopDir 'build'
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
$VersionFile = Join-Path $BuildDir 'version.txt'
Set-Content -LiteralPath $VersionFile -Value $Version -Encoding ascii -NoNewline
$VersionInfoFile = Join-Path $BuildDir 'version_info.txt'

$NumericParts = @()
$VersionMatch = [regex]::Match($Version, '^(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:\.(\d+))?')
if ($VersionMatch.Success) {
    for ($i = 1; $i -le 4; $i++) {
        $group = $VersionMatch.Groups[$i]
        $NumericParts += if ($group.Success -and $group.Value) { [int]$group.Value } else { 0 }
    }
} else {
    $NumericParts = @(0, 0, 0, 0)
}
$VersionTuple = $NumericParts -join ', '
$VersionInfoContent = @"
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=($VersionTuple),
    prodvers=($VersionTuple),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'OmniLocal AI'),
      StringStruct('FileDescription', 'OmniLocal AI Desktop'),
      StringStruct('FileVersion', '$SafeVersion'),
      StringStruct('InternalName', 'OmniLocal'),
      StringStruct('OriginalFilename', 'OmniLocal.exe'),
      StringStruct('ProductName', 'OmniLocal AI'),
      StringStruct('ProductVersion', '$SafeVersion')
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@
Set-Content -LiteralPath $VersionInfoFile -Value $VersionInfoContent -Encoding ascii

Write-Host "Compiling OmniLocal.exe versione $Version (PyInstaller onefile + windowed + Edge WebView2)..."
Set-Location $DesktopDir
& $Py -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name 'OmniLocal' `
    --icon $IconPath `
    --add-data "$PngPath;assets" `
    --add-data "$VersionFile;." `
    --version-file $VersionInfoFile `
    --hidden-import 'pystray._win32' `
    --hidden-import 'webview.platforms.edgechromium' `
    --hidden-import 'clr_loader' `
    --hidden-import 'pythonnet' `
    $Entry
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$BuiltExe = Join-Path $DesktopDir 'dist\OmniLocal.exe'
$TargetExe = Join-Path $RootDir 'OmniLocal.exe'
Copy-Item -Force $BuiltExe $TargetExe

$Info = Get-Item -LiteralPath $TargetExe
$FileVersion = [string]$Info.VersionInfo.FileVersion
$ProductVersion = [string]$Info.VersionInfo.ProductVersion
if ($FileVersion -ne $Version -and $ProductVersion -ne $Version) {
    throw "Versione exe non corrispondente: attesa '$Version', trovata FileVersion='$FileVersion' ProductVersion='$ProductVersion'"
}

Invoke-DesktopSigning -TargetExe $TargetExe

$Info = Get-Item -LiteralPath $TargetExe
$Sha256 = (Get-FileHash -LiteralPath $TargetExe -Algorithm SHA256).Hash
Write-Host ("BUILD OK: {0} v{1} ({2:N2} MB, SHA256 {3})" -f $Info.FullName, $Version, ($Info.Length / 1MB), $Sha256) -ForegroundColor Green
