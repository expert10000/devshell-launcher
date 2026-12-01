param([string]$Python = 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe',
      [string]$Distro = 'Ubuntu', [string]$OutputRoot)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$runRoot = if ($OutputRoot) { [System.IO.Path]::GetFullPath($OutputRoot) } else {
    Join-Path $repo ('.scientific\sage-qualification-acceptance-' + [guid]::NewGuid().ToString('N'))
}
if (!(Test-Path -LiteralPath $Python)) { throw "Sage qualification Python is missing: $Python" }
$dirty = & git -C $repo status --porcelain --untracked-files=no
if ($LASTEXITCODE -ne 0 -or $dirty) { throw 'Commit Sage qualification sources before acceptance.' }
$commit = (& git -C $repo rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Could not resolve the Sage source commit.' }
if (Test-Path -LiteralPath $runRoot) { throw "Acceptance directory already exists: $runRoot" }
New-Item -ItemType Directory -Path $runRoot | Out-Null
$request = @{ schemaVersion = 1; runId = [guid]::NewGuid().ToString('N');
    runtimeId = 'sage-wsl'; recipeId = 'sage.qualify-exact'; operation = 'sage.qualify-exact' }
$request | ConvertTo-Json -Compress | Set-Content -Encoding utf8 (Join-Path $runRoot 'request.json')
& $Python (Join-Path $repo 'tools\scientific-sage-qualify.py') --output-root $runRoot --distro $Distro
if ($LASTEXITCODE -ne 0) { throw "Sage qualification failed; evidence retained in $runRoot" }
$resultPath = Join-Path $runRoot 'results.json'
$result = Get-Content -Raw -LiteralPath $resultPath | ConvertFrom-Json
if ($result.state -ne 'succeeded' -or $result.sageExactEvidence.suiteId -ne 'sage-exact-qualification-v2' -or
    $result.sageExactEvidence.cases.Count -ne 12 -or $result.validatedCapabilities.Count -ne 4) {
    throw "Sage qualification summary is incomplete; evidence retained in $runRoot"
}
$manifest = @{ schemaVersion = 1; kind = 'sage.exact-l3-acceptance'; sourceCommit = $commit;
    suiteId = $result.sageExactEvidence.suiteId; cases = $result.sageExactEvidence.cases.Count;
    resultSha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $resultPath).Hash.ToLowerInvariant() }
$manifest | ConvertTo-Json -Compress | Set-Content -Encoding utf8 (Join-Path $runRoot 'acceptance.json')
Write-Host "PASS: Sage L3 qualification evidence retained in $runRoot"
