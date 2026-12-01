param([string]$Python = 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe',
      [string]$Distro = 'Ubuntu', [string]$OutputRoot)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$runRoot = if ($OutputRoot) { [System.IO.Path]::GetFullPath($OutputRoot) } else {
    Join-Path $repo ('.scientific\sage-broker-acceptance-' + [guid]::NewGuid().ToString('N'))
}
$profile = Join-Path $runRoot 'profile.json'
$jobs = Join-Path $runRoot 'jobs'
$previous = [Environment]::GetEnvironmentVariable('DEVSHELL_SAGE_BROKER_CONFIG', 'Process')

try {
    if (!(Test-Path -LiteralPath $Python)) { throw "Sage broker Python is missing: $Python" }
    New-Item -ItemType Directory -Path $runRoot -Force | Out-Null
    & $Python (Join-Path $repo 'tools\scientific-broker\sage_exact_profile.py') `
        --source-root $repo --jobs-root $jobs --python $Python --distro $Distro --output $profile
    if ($LASTEXITCODE -ne 0) { throw 'Candidate Sage broker profile failed source verification.' }
    & $Python (Join-Path $repo 'tools\scientific-broker\broker.py') verify --config $profile
    if ($LASTEXITCODE -ne 0) { throw 'Candidate Sage broker discovery failed.' }
    [Environment]::SetEnvironmentVariable('DEVSHELL_SAGE_BROKER_CONFIG', $profile, 'Process')
    & $Python (Join-Path $repo 'tests\scientific-sage-broker-live.py')
    if ($LASTEXITCODE -ne 0) { throw 'Candidate Sage broker HTTP acceptance failed.' }
    Write-Host "PASS: candidate Sage broker evidence retained in $runRoot"
}
finally {
    [Environment]::SetEnvironmentVariable('DEVSHELL_SAGE_BROKER_CONFIG', $previous, 'Process')
}
