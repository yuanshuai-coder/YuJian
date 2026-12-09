param(
    [ValidateRange(1024, 65535)][int]$ApiPort = 8000,
    [ValidateRange(1024, 65535)][int]$WebPort = 18081,
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $projectRoot 'frontend'
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$runDir = Join-Path $projectRoot '.local-run'
$localApiUrl = "http://127.0.0.1:$ApiPort"
$localWebUrl = "http://127.0.0.1:$WebPort"

function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable $($Arguments -join ' ') failed (exit $LASTEXITCODE)."
    }
}

function Get-ProjectListener([int]$Port, [string]$CommandPattern) {
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    foreach ($listener in $listeners) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
        if ($listener.LocalAddress -ne '127.0.0.1' -or
            $process.CommandLine -notmatch [regex]::Escape($projectRoot) -or
            $process.CommandLine -notmatch $CommandPattern) {
            throw "Port $Port is in use by $($process.Name) (PID $($listener.OwningProcess)). Choose a different port with -ApiPort or -WebPort."
        }
    }
    return ($listeners.Count -gt 0)
}

function Test-DockerEngine {
    try {
        & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Confirm-DependencyPorts {
    $configuration = & docker compose config --format json
    if ($LASTEXITCODE -ne 0) { throw 'Could not read local Docker Compose configuration.' }
    $services = ($configuration | Out-String | ConvertFrom-Json).services
    foreach ($service in 'mysql', 'redis', 'minio') {
        foreach ($mapping in $services.$service.ports) {
            $port = [int]$mapping.published
            if ($port -in @($ApiPort, $WebPort)) { throw "Port $port is reserved for $service in compose.yaml." }
            $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)
            if (!$listeners.Count) { continue }
            $active = @(docker compose ps --quiet --status running $service)
            if ($LASTEXITCODE -ne 0 -or !$active.Count) { throw "Port $port is already occupied; it is required by $service." }
            $published = & docker compose port $service $mapping.target
            if ($LASTEXITCODE -ne 0 -or $published -ne "127.0.0.1:$port") {
                throw "Port $port is already occupied; it does not match the running $service mapping."
            }
        }
    }
    return $services.mysql.image
}

function Wait-Web([string]$Url, [string]$LogPath) {
    for ($attempt = 0; $attempt -lt 25; $attempt++) {
        try {
            $reply = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($reply.StatusCode -eq 200) { return }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    throw "No healthy response from $Url. See $LogPath."
}

function Sync-Dependencies([string]$LockFile, [string]$Marker, [bool]$Ready, [scriptblock]$Install) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead((Resolve-Path -LiteralPath $LockFile).Path)
    try { $hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') }
    finally { $stream.Dispose(); $sha.Dispose() }
    if ($Ready -and (Test-Path -LiteralPath $Marker) -and (Get-Content -LiteralPath $Marker -Raw).Trim() -eq $hash) { return }
    & $Install
    Set-Content -LiteralPath $Marker -Value $hash -Encoding ASCII
}

function Test-FrontendDependencies {
    @'
const fs = require('node:fs');
try {
  const lock = require('./frontend/package-lock.json').packages;
  const installed = require('./frontend/node_modules/.package-lock.json').packages;
  const direct = require('./frontend/package.json').devDependencies;
  if (!Object.keys(direct).every(name => installed['node_modules/' + name])) process.exit(1);
  if (!Object.entries(installed).every(([name, item]) =>
    lock[name]?.version === item.version && fs.existsSync('frontend/' + name))) process.exit(1);
} catch { process.exit(1); }
'@ | & node -
    return ($LASTEXITCODE -eq 0)
}

function Confirm-FrontendInstallIsIdle {
    $prefix = [regex]::Escape((Join-Path $frontend 'node_modules'))
    $active = Get-CimInstance Win32_Process -Filter "Name='node.exe'" |
        Where-Object { $_.CommandLine -match $prefix -and $_.CommandLine -match 'vite[\\/]+bin[\\/]+vite\.js' }
    if ($active) {
        throw 'Stop this project''s Vite processes before updating frontend dependencies. Windows locks active native modules.'
    }
}

Push-Location -LiteralPath $projectRoot
try {
    Write-Host '[1/3] Checking local environment'
    foreach ($command in 'docker', 'uv', 'node', 'npm.cmd') {
        if (!(Get-Command $command -ErrorAction SilentlyContinue)) { throw "$command is required. Install Docker Desktop, uv, and Node.js." }
    }
    Invoke-Checked 'docker' @('compose', 'version')
    $nodeVersion = [version]((& node --version).Trim().TrimStart('v'))
    $supportedNode = ($nodeVersion.Major -eq 20 -and $nodeVersion.Minor -ge 19) -or $nodeVersion -ge [version]'22.12'
    if (!$supportedNode) { throw 'Use Node.js 20.19+ or 22.12+ for this Vite project.' }
    $dockerEndpoint = & docker context inspect --format '{{.Endpoints.docker.Host}}'
    if ($LASTEXITCODE -ne 0 -or $env:DOCKER_HOST -or $dockerEndpoint -notlike 'npipe://*') {
        throw 'Select the local Docker Desktop context and unset DOCKER_HOST before running this script.'
    }

    Write-Host '[2/3] Checking frontend and API ports'
    if ($ApiPort -eq $WebPort) { throw 'The API and frontend ports must be different.' }
    $reuseApi = Get-ProjectListener $ApiPort 'uvicorn.+backend\.main:app'
    $reuseWeb = Get-ProjectListener $WebPort 'vite[\\/]+bin[\\/]+vite\.js.*preview'
    $previewRecord = Join-Path $runDir "web-$WebPort.api"
    if ($reuseWeb) {
        $existingApi = if (Test-Path -LiteralPath $previewRecord) { (Get-Content -LiteralPath $previewRecord -Raw).Trim() } else { '8000' }
        if ($existingApi -ne "$ApiPort") { throw 'Use a free -WebPort when changing the API port of a running preview.' }
    }
    if ($CheckOnly) {
        Write-Host ("Preflight passed. API: {0} (reuse={1}); Web: {2} (reuse={3})" -f $ApiPort,$reuseApi,$WebPort,$reuseWeb)
        exit 0
    }

    Write-Host '[3/3] Starting local dependencies and application'
    if (!(Test-DockerEngine)) {
        $desktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
        if (!(Test-Path -LiteralPath $desktop)) { throw 'Start Docker Desktop before running this script.' }
        Start-Process -FilePath $desktop -WindowStyle Hidden
        for ($attempt = 0; $attempt -lt 30; $attempt++) {
            Start-Sleep -Seconds 2
            if (Test-DockerEngine) { break }
        }
        if (!(Test-DockerEngine)) { throw 'Docker Desktop did not become ready. Check Docker Desktop and try again.' }
    }
    New-Item -ItemType Directory -Path $runDir -Force | Out-Null
    & (Join-Path $projectRoot 'docker\init-env.ps1')
    $mysqlImage = Confirm-DependencyPorts

    if (!(Test-Path -LiteralPath $python)) { Invoke-Checked 'uv' @('venv','--python','3.11','.venv') }
    Sync-Dependencies 'requirements.txt' (Join-Path $runDir 'python-lock.sha256') (Test-Path -LiteralPath $python) {
        Invoke-Checked 'uv' @('pip','sync','--python',$python,'requirements.txt')
    }
    'from backend.core.config import getenv; assert getenv("MYSQL_HOST", "127.0.0.1") in {"127.0.0.1", "localhost", "::1"}, "The startup script requires a local MySQL server"' | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Check the local database settings in .env.' }
    $mysqlImageId = & docker image ls --quiet $mysqlImage
    if ($LASTEXITCODE -ne 0) { throw 'Could not check the local MySQL image.' }
    if (!$mysqlImageId) {
        Invoke-Checked 'docker' @('compose','build','mysql')
    }
    Invoke-Checked 'docker' @('compose','up','-d','--no-build','--wait','--wait-timeout','120','mysql','redis','minio')
    Invoke-Checked $python @('-m','alembic','upgrade','head')

    if (!(Test-FrontendDependencies)) {
        Confirm-FrontendInstallIsIdle
        Invoke-Checked 'npm.cmd' @('--prefix','frontend','ci')
    }
    Invoke-Checked 'npm.cmd' @('--prefix','frontend','run','build')

    $env:HOUSE_DEMO_VERIFICATION = '1'
    $env:HOUSE_PROXY_FILES = '1'
    $env:HOUSE_API_ORIGIN = $localApiUrl
    $apiLog = Join-Path $runDir "api-$ApiPort.err.log"
    $webLog = Join-Path $runDir "web-$WebPort.err.log"
    if (!$reuseApi) {
        $appDirectory = '"' + $projectRoot + '"'
        Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','backend.main:app','--app-dir',$appDirectory,'--host','127.0.0.1','--port',"$ApiPort",'--reload','--reload-dir','backend') `
            -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runDir "api-$ApiPort.out.log") -RedirectStandardError $apiLog
    }
    Wait-Web "$localApiUrl/api/health" $apiLog
    if (!$reuseWeb) {
        $viteScript = '"' + (Join-Path $frontend 'node_modules\vite\bin\vite.js') + '"'
        Start-Process -FilePath 'node.exe' -ArgumentList @($viteScript,'preview','--host','127.0.0.1','--port',"$WebPort") `
            -WorkingDirectory $frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runDir "web-$WebPort.out.log") -RedirectStandardError $webLog
    }
    Wait-Web "$localWebUrl/api/health" $webLog
    Set-Content -LiteralPath $previewRecord -Value $ApiPort -Encoding ASCII
    Write-Host "Frontend: $localWebUrl/"
    Write-Host "API docs: $localApiUrl/docs"
    Write-Host "Logs:     $runDir"
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    Pop-Location
}
