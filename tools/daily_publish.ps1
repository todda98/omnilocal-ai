# OmniLocal — publish giornaliero su GitHub.
# Se ci sono modifiche nel worktree: le registra in CHANGELOG (sezione Unreleased),
# crea un commit "chore(daily)" con riepilogo (diffstat), tagga la release successiva
# (patch +1 dall'ultimo tag vX.Y.Z) e pusha main + tag.
# DB/config/dist sono coperti da .gitignore e non vengono mai pubblicati.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$log = Join-Path $root 'daily_publish.log'
function Log([string]$m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $m" | Out-File -Append -Encoding utf8 $log }

git fetch origin --tags --quiet 2>$null
$status = git status --porcelain
if (-not $status) { Log 'nessuna modifica: niente da pubblicare.'; exit 0 }

$date = Get-Date -Format 'yyyy-MM-dd'
git add -A
$files = (git diff --cached --name-only | Measure-Object).Count
$stat = (git diff --cached --shortstat | Select-Object -Last 1).Trim()
if (-not $stat) { Log 'nessuna modifica staged dopo add: niente da pubblicare.'; exit 0 }

# Riepilogo giornaliero in CHANGELOG, sezione Unreleased (creata se assente).
$changelog = Join-Path $root 'CHANGELOG.md'
$bullet = "- $date - aggiornamento giornaliero automatico ($files file: $stat)."
if (Test-Path $changelog) {
    $text = Get-Content $changelog -Raw
    if ($text -match '## \[Unreleased\]') {
        $text = $text -replace '(## \[Unreleased\]\s*\n)', "`$1$bullet`n"
    } else {
        $text = $text -replace '(?m)^(## \[)', "## [Unreleased]`n$bullet`n`n`$1"
    }
    Set-Content -Path $changelog -Value $text -Encoding utf8 -NoNewline
    git add CHANGELOG.md
}

git commit -m "chore(daily): aggiornamento $date" -m $bullet | Out-Null
if ($LASTEXITCODE -ne 0) { Log 'commit fallito.'; exit 1 }

$last = git describe --tags --abbrev=0 --match 'v*.*.*' 2>$null
if ($last -match '^v(\d+)\.(\d+)\.(\d+)$') {
    $tag = "v$($Matches[1]).$($Matches[2]).$([int]$Matches[3] + 1)"
} else {
    $tag = "v2.6.12"
}
git tag -a $tag -m "Daily update $date" 2>$null

git push origin main 2>&1 | Out-String | ForEach-Object { Log $_.Trim() }
git push origin $tag 2>&1 | Out-String | ForEach-Object { Log $_.Trim() }
Log "pubblicato $tag - $bullet"
