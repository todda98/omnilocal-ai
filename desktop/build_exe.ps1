$ErrorActionPreference = 'Stop'
$DesktopDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $DesktopDir
$VenvDir = Join-Path $DesktopDir '.venv-desktop'
$Py = Join-Path $VenvDir 'Scripts\python.exe'

Write-Host '=== OmniLocal AI Desktop (.exe) Build ===' -ForegroundColor Cyan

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

Write-Host 'Compiling OmniLocal.exe (PyInstaller onefile + windowed + Edge WebView2)...'
Set-Location $DesktopDir
& $Py -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name 'OmniLocal' `
    --icon $IconPath `
    --add-data "$PngPath;assets" `
    --hidden-import 'pystray._win32' `
    --hidden-import 'webview.platforms.edgechromium' `
    --hidden-import 'clr_loader' `
    --hidden-import 'pythonnet' `
    $Entry
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$BuiltExe = Join-Path $DesktopDir 'dist\OmniLocal.exe'
$TargetExe = Join-Path $RootDir 'OmniLocal.exe'
Copy-Item -Force $BuiltExe $TargetExe

$Info = Get-Item $TargetExe
Write-Host ("BUILD OK: {0} ({1:N2} MB)" -f $Info.FullName, ($Info.Length / 1MB)) -ForegroundColor Green
