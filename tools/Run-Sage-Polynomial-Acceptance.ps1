param([switch]$SkipBuild, [int]$CdpPort = 9481,
      [string]$JupyterPython = 'G:\master\.venvs\devshell-jupyter\Scripts\python.exe')

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$app = Join-Path $repo 'BatchLauncher\bin\Release\net8.0-windows\BatchLauncher.exe'
$url = "http://127.0.0.1:$CdpPort"
$oldCdpArgs = [Environment]::GetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', 'Process')
$oldCdpUrl = [Environment]::GetEnvironmentVariable('DEVSHELL_CDP_URL', 'Process')
$oldPython = [Environment]::GetEnvironmentVariable('DEVSHELL_JUPYTER_PYTHON', 'Process')
$ownedApp = $null

try {
    if (!(Test-Path -LiteralPath $JupyterPython)) { throw "Jupyter Python is missing: $JupyterPython" }
    if (Get-NetTCPConnection -LocalPort $CdpPort -State Listen -ErrorAction SilentlyContinue) {
        throw "CDP port $CdpPort is already in use."
    }
    if (!$SkipBuild) {
        Push-Location (Join-Path $repo 'DevShell\ui\dev-ui-react')
        try {
            if (!(Test-Path node_modules)) { & npm ci; if ($LASTEXITCODE -ne 0) { throw 'Frontend install failed.' } }
            & npm run build
            if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
        } finally { Pop-Location }
        & dotnet build (Join-Path $repo 'BatchLauncher\BatchLauncher.csproj') -c Release --no-restore
        if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }
    }
    [Environment]::SetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', "--remote-debugging-port=$CdpPort", 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_CDP_URL', $url, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_PYTHON', $JupyterPython, 'Process')
    $ownedApp = Start-Process -FilePath $app -WorkingDirectory (Split-Path -Parent $app) -WindowStyle Hidden -PassThru
    $ready = $false
    for ($attempt = 0; $attempt -lt 90; $attempt++) {
        if ($ownedApp.HasExited) { throw 'DevShell exited before WebView2 was ready.' }
        try {
            $targets = Invoke-RestMethod "$url/json/list" -TimeoutSec 2
            if (@($targets | Where-Object { $_.url -like '*app.local*' }).Count -gt 0) { $ready = $true; break }
        } catch { }
        Start-Sleep -Seconds 1
    }
    if (!$ready) { throw "DevShell WebView2 did not appear at $url." }
    & node (Join-Path $repo 'tests\sage-polynomial-panel-ui-checks.mjs')
    if ($LASTEXITCODE -ne 0) { throw 'Polynomial Sage/Jupyter desktop check failed.' }
}
finally {
    if ($ownedApp -and !$ownedApp.HasExited) {
        Stop-Process -Id $ownedApp.Id -Force
        $null = $ownedApp.WaitForExit(10000)
    }
    [Environment]::SetEnvironmentVariable('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', $oldCdpArgs, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_CDP_URL', $oldCdpUrl, 'Process')
    [Environment]::SetEnvironmentVariable('DEVSHELL_JUPYTER_PYTHON', $oldPython, 'Process')
}
