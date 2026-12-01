param([string]$Python = 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe',
      [string]$Distro = 'Ubuntu', [string]$OutputRoot)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$runRoot = if ($OutputRoot) { [System.IO.Path]::GetFullPath($OutputRoot) } else {
    Join-Path $repo ('.scientific\sage-reproducibility-' + [guid]::NewGuid().ToString('N'))
}
if (Test-Path -LiteralPath $runRoot) { throw "Acceptance directory already exists: $runRoot" }
New-Item -ItemType Directory -Path $runRoot | Out-Null
$first = Join-Path $runRoot 'first'
$second = Join-Path $runRoot 'second'
$qualification = Join-Path $PSScriptRoot 'Run-Sage-Qualification-Acceptance.ps1'
foreach ($directory in @($first, $second)) {
    & pwsh -NoProfile -File $qualification -Python $Python -Distro $Distro -OutputRoot $directory
    if ($LASTEXITCODE -ne 0) { throw "Sage reproducibility child run failed; evidence retained in $runRoot" }
}
$reproduce = Join-Path $PSScriptRoot 'scientific-sage-reproduce.py'
$record = Join-Path $runRoot 'reproducibility.json'
& $Python $reproduce seal --source-root $repo --first $first --second $second --python $Python --output $record
if ($LASTEXITCODE -ne 0) { throw "Sage reproducibility seal failed; evidence retained in $runRoot" }
& $Python $reproduce verify --record $record
if ($LASTEXITCODE -ne 0) { throw "Sage reproducibility cold verification failed; evidence retained in $runRoot" }
Write-Host "PASS: candidate Sage reproducibility evidence retained in $runRoot"
