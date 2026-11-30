param([switch]$SkipBuild, [int]$CdpPort = 9237, [string]$JupyterPython,
      [string]$JupyterRoot, [string]$ProfileId = 'profile-laptop')

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$app = Join-Path $repo 'BatchLauncher\bin\Release\net8.0-windows\BatchLauncher.exe'
$profile = Get-Content -LiteralPath (Join-Path $repo "BatchLauncher\profiles\$ProfileId.json") -Raw | ConvertFrom-Json
$workspaceRoot = $profile.globals.workspaceRoot
$python = if ($JupyterPython) { $JupyterPython } elseif ($env:DEVSHELL_JUPYTER_PYTHON) {
    $env:DEVSHELL_JUPYTER_PYTHON
} else { Join-Path $workspaceRoot '.venvs\devshell-jupyter\Scripts\python.exe' }
$jupyterRoot = if ($JupyterRoot) { $JupyterRoot } else { Join-Path $repo 'JupyterWorkspace' }
$controller = Join-Path $repo 'BatchLauncher\service_control.py'
$local = Join-Path $env:LOCALAPPDATA 'DevShellLauncher'
$sha = [System.Security.Cryptography.SHA256]::Create()
$hash = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($ProfileId))).Replace('-', '')
$sha.Dispose()
$paths = @(
    (Join-Path $local 'workspace-profile.json'),
    (Join-Path (Join-Path $local 'workspace-tabs') "$hash.json"),
    (Join-Path (Join-Path $local 'browser') (Join-Path $hash 'tabs.json')),
    (Join-Path $repo 'BatchLauncher\state.json')
)
$saved = @{}
foreach ($path in $paths) {
    $saved[$path] = if (Test-Path -LiteralPath $path) { [System.IO.File]::ReadAllBytes($path) } else { $null }
}
$previousArgs = [Environment]::GetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', 'Process')
$previousCdp = [Environment]::GetEnvironmentVariable('DEVSHELL_CDP_URL', 'Process')
$previousPython = [Environment]::GetEnvironmentVariable('DEVSHELL_JUPYTER_PYTHON', 'Process')
$previousRoot = [Environment]::GetEnvironmentVariable('DEVSHELL_JUPYTER_ROOT', 'Process')
$previousProfile = [Environment]::GetEnvironmentVariable('DEVSHELL_JUPYTER_PROFILE', 'Process')
$ownedApp = $null
$initialState = $null

function Start-CheckApp {
    $script:ownedApp = Start-Process -FilePath $app -WorkingDirectory (Split-Path -Parent $app) -WindowStyle Normal -PassThru
    $cdpUrl = "http://127.0.0.1:$CdpPort"
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        if ($script:ownedApp.HasExited) { throw 'DevShell exited before WebView2 was ready.' }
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
        $null = $script:ownedApp.CloseMainWindow()
        if (!$script:ownedApp.WaitForExit(10000)) { Stop-Process -Id $script:ownedApp.Id -Force }
    }
    $script:ownedApp = $null
    # WebView2 can outlive the WinForms process briefly. Wait for its old CDP
    # target to disappear so the next launch cannot be mistaken for the old one.
    $cdpUrl = "http://127.0.0.1:$CdpPort"
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        try {
            $targets = Invoke-RestMethod "$cdpUrl/json/list" -TimeoutSec 1
            if (@($targets | Where-Object { $_.url -like '*app.local*' }).Count -eq 0) { break }
        } catch { break }
        Start-Sleep -Milliseconds 250
    }
}

try {
    if (Get-Process BatchLauncher -ErrorAction SilentlyContinue) { throw 'Close DevShell before this acceptance check.' }
    if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $jupyterRoot)) { throw 'The laptop Jupyter environment is not prepared.' }
    $initialState = (& $python $controller status --root $jupyterRoot --port 8890 --no-open | ConvertFrom-Json).state
    if (!$SkipBuild) {
        Push-Location (Join-Path $repo 'DevShell\ui\dev-ui-react')
        try { & npm run build; if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' } }
        finally { Pop-Location }
        & dotnet build (Join-Path $repo 'BatchLauncher\BatchLauncher.csproj') -c Release --no-restore
        if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }
    }
    [Environment]::SetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', "--remote-debugging-port=$CdpPort", 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_CDP_URL', "http://127.0.0.1:$CdpPort", 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_PYTHON', $python, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_ROOT', $jupyterRoot, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_PROFILE', $ProfileId, 'Process')
    Start-CheckApp
    & node (Join-Path $repo 'tests\jupyter-auth-reopen-ui-checks.mjs') prepare
    if ($LASTEXITCODE -ne 0) { throw 'Jupyter prepare phase failed.' }
    Stop-CheckApp
    Start-CheckApp
    & node (Join-Path $repo 'tests\jupyter-auth-reopen-ui-checks.mjs') verify
    if ($LASTEXITCODE -ne 0) { throw 'Jupyter restart verification failed.' }
    Write-Host 'PASS: authenticated Jupyter reopens after a real DevShell restart'
}
finally {
    Stop-CheckApp
    if ($initialState -eq 'stopped') {
        $result = & $python $controller stop --root $jupyterRoot --port 8890 --no-open | ConvertFrom-Json
        if ($result.state -ne 'stopped') { Write-Warning "Test Jupyter service cleanup: $($result.message)" }
    }
    [Environment]::SetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', $previousArgs, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_CDP_URL', $previousCdp, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_PYTHON', $previousPython, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_ROOT', $previousRoot, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_PROFILE', $previousProfile, 'Process')
    foreach ($path in $paths) {
        if ($null -ne $saved[$path]) {
            $parent = Split-Path -Parent $path
            if (!(Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
            [System.IO.File]::WriteAllBytes($path, $saved[$path])
        } elseif (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force }
    }
}
