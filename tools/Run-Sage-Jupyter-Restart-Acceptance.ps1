param([switch]$SkipBuild, [int]$CdpPort = 9479,
      [string]$JupyterPython = 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe')

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$app = Join-Path $repo 'BatchLauncher\bin\Release\net8.0-windows\BatchLauncher.exe'
$stateFile = Join-Path ([System.IO.Path]::GetTempPath()) ("devshell-sage-restart-{0:N}.json" -f [guid]::NewGuid())
$previous = @{}
foreach ($key in @('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', 'DEVSHELL_CDP_URL',
                  'DEVSHELL_JUPYTER_PYTHON', 'DEVSHELL_RESTART_CHECK_STATE', 'DEVSHELL_APP_PID')) {
    $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}
$ownedApp = $null
$cdpUrl = "http://127.0.0.1:$CdpPort"

function Start-CheckApp {
    $script:ownedApp = Start-Process -FilePath $app -WorkingDirectory (Split-Path -Parent $app) -WindowStyle Hidden -PassThru
    [Environment]::SetEnvironmentVariable('DEVSHELL_APP_PID', "$($script:ownedApp.Id)", 'Process')
    for ($attempt = 0; $attempt -lt 90; $attempt++) {
        if ($script:ownedApp.HasExited) { throw 'DevShell exited before its WebView2 page was ready.' }
        try {
            $targets = Invoke-RestMethod "$cdpUrl/json/list" -TimeoutSec 2
            if (@($targets | Where-Object { $_.url -like '*app.local*' }).Count -gt 0) { return }
        } catch { }
        Start-Sleep -Seconds 1
    }
    throw "DevShell WebView2 did not appear at $cdpUrl."
}

function Stop-CheckApp {
    if ($script:ownedApp -and !$script:ownedApp.HasExited) {
        Stop-Process -Id $script:ownedApp.Id -Force
        $null = $script:ownedApp.WaitForExit(10000)
    }
    $script:ownedApp = $null
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        try {
            $targets = Invoke-RestMethod "$cdpUrl/json/list" -TimeoutSec 1
            if (@($targets | Where-Object { $_.url -like '*app.local*' }).Count -eq 0) { break }
        } catch { break }
        Start-Sleep -Milliseconds 250
    }
}

try {
    if (!(Test-Path -LiteralPath $JupyterPython)) { throw "Jupyter Python is missing: $JupyterPython" }
    $listener = Get-NetTCPConnection -LocalPort $CdpPort -State Listen -ErrorAction SilentlyContinue
    if ($listener) { throw "CDP port $CdpPort is already in use." }
    if (!$SkipBuild) {
        & dotnet build (Join-Path $repo 'BatchLauncher\BatchLauncher.csproj') -c Release --no-restore
        if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }
    }
    [Environment]::SetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', "--remote-debugging-port=$CdpPort", 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_CDP_URL', $cdpUrl, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_PYTHON', $JupyterPython, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_RESTART_CHECK_STATE', $stateFile, 'Process')

    Start-CheckApp
    & node (Join-Path $repo 'tests\sage-jupyter-restart-ui-checks.mjs') prepare
    if ($LASTEXITCODE -ne 0) { throw 'Interrupted notebook prepare phase failed.' }
    if (!$ownedApp.WaitForExit(10000)) { throw 'Prepare phase did not terminate the owned desktop process.' }
    Stop-CheckApp
    Start-CheckApp
    & node (Join-Path $repo 'tests\sage-jupyter-restart-ui-checks.mjs') verify
    if ($LASTEXITCODE -ne 0) { throw 'Notebook restart recovery verification failed.' }
    Write-Host "PASS: Sage notebook desktop restart recovery ($stateFile)"
}
finally {
    Stop-CheckApp
    foreach ($key in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
    }
}
