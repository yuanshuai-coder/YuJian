param(
    [ValidateRange(1024, 65535)][int]$ApiPort = 8000,
    [ValidateRange(1024, 65535)][int]$WebPort = 18081,
    [switch]$CheckOnly,
    [switch]$NoBrowser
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

function Get-ListenerIds([int]$Port) {
    Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
}

function Clear-StartupPort([int]$Port, [string]$Label) {
    Write-Host "  Checking $Port ($Label)"
    $currentSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $targets = foreach ($listenerId in @(Get-ListenerIds $Port)) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$listenerId"
        if (!$process) { continue }
        # A Python/uvicorn reloader or Windows venv launcher can own the parent, not the socket.
        $projectCommand = $process.CommandLine
        $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ParentProcessId)"
        if ($parent -and $parent.Name -eq 'python.exe' -and $parent.CreationDate -le $process.CreationDate -and
            $parent.CommandLine -match [regex]::Escape($projectRoot) -and $parent.CommandLine -match 'uvicorn.+backend\.main:app') {
            $process = $parent
            $projectCommand = $parent.CommandLine
        }
        $projectProcess = $projectCommand -match [regex]::Escape($projectRoot) -and
            $projectCommand -match 'uvicorn.+backend\.main:app|vite[\\/]+bin[\\/]+vite\.js'
        $owner = Invoke-CimMethod -InputObject $process -MethodName GetOwnerSid
        $runningProcess = Get-Process -Id $process.ProcessId -ErrorAction SilentlyContinue
        $service = Get-CimInstance Win32_Service -Filter "ProcessId=$($process.ProcessId)"
        if (!$runningProcess) { continue }
        if ($owner.Sid -ne $currentSid -or $process.ProcessId -eq $PID -or $service -or
            !$process.ExecutablePath -or $process.ExecutablePath.StartsWith("$env:windir\", [StringComparison]::OrdinalIgnoreCase) -or
            $process.Name -match '^(?:docker|com\.docker|wsl|vmmem|vpnkit|podman)' -or
            (!$projectProcess -and ($runningProcess.MainWindowHandle -ne 0 -or $process.Name -match '^(?:pwsh|powershell|cmd|WindowsTerminal|Code|devenv)\.exe$'))) {
            throw "Port $Port is held by a protected process: $($process.Name) (PID $listenerId). Close it or change the port."
        }
        [pscustomobject]@{ Listener = $listenerId; Process = $process; Project = $projectProcess }
    }
    foreach ($target in $targets) {
        if ($target.Listener -notin @(Get-ListenerIds $Port)) { continue }
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($target.Process.ProcessId)"
        if (!$process -or $process.CreationDate -ne $target.Process.CreationDate) { throw "Port $Port changed owners. Run startup again." }
        Write-Host "    Stopping $($process.Name) (PID $($process.ProcessId))"
        if ($target.Project) { Invoke-Checked 'taskkill.exe' @('/PID', "$($process.ProcessId)", '/T', '/F') }
        else { Stop-Process -Id $process.ProcessId -Force }
    }
    for ($attempt = 0; $attempt -lt 10; $attempt++) {
        if (!@(Get-ListenerIds $Port).Count) { return }
        Start-Sleep -Milliseconds 350
    }
    throw "Port $Port is still occupied. Check the listener and retry."
}

function Test-DockerEngine {
    try {
        & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Get-ComposeServices {
    $configuration = & docker compose config --format json
    if ($LASTEXITCODE -ne 0) { throw 'Could not read local Docker Compose configuration.' }
    return ($configuration | Out-String | ConvertFrom-Json).services
}

function Confirm-DependencyPorts($Services) {
    $seen = @($ApiPort, $WebPort)
    foreach ($service in 'mysql', 'redis', 'minio') {
        foreach ($mapping in $Services.$service.ports) {
            $port = [int]$mapping.published
            if ($port -in $seen) { throw "Duplicate configured port $port ($service)." }
            $seen += $port
            $active = @(docker compose ps --quiet --status running $service)
            if ($LASTEXITCODE -ne 0) { throw "Could not check the running $service container." }
            if ($active.Count) {
                $published = & docker compose port $service $mapping.target
                if ($LASTEXITCODE -ne 0 -or $published -ne "127.0.0.1:$port") { throw "Running $service has unexpected port mappings. Check compose.yaml and .env." }
                Write-Host "  Keeping $port ($service already running)"
            } else {
                Clear-StartupPort $port $service
            }
        }
    }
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
$startupLock = $null
try {
    Write-Host '[1/5] Checking local environment'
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

    if ($ApiPort -eq $WebPort) { throw 'The API and frontend ports must be different.' }
    if ($CheckOnly) {
        $ports = @($ApiPort, $WebPort, 13306, 6379, 9000, 9001)
        if (Test-Path -LiteralPath '.env') {
            $services = Get-ComposeServices
            $ports = @($ApiPort, $WebPort) + @('mysql', 'redis', 'minio' | ForEach-Object { $services.$_.ports.published })
        }
        foreach ($port in $ports) {
            $listeners = @(Get-ListenerIds $port)
            $state = if ($listeners.Count) { "LISTEN PID $($listeners -join ', ')" } else { 'free' }
            Write-Host "  ${port}: $state"
        }
        if (!(Test-DockerEngine)) { Write-Host 'Docker engine is not ready; normal startup will try to launch Docker Desktop.' }
        exit 0
    }

    New-Item -ItemType Directory -Path $runDir -Force | Out-Null
    try { $startupLock = [IO.File]::Open((Join-Path $runDir 'startup.lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
    catch [IO.IOException] { throw 'Another local startup is already running.' }
    Write-Host '[2/5] Preparing Docker containers'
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
    $dockerOS = & docker info --format '{{.OSType}}'
    if ($LASTEXITCODE -ne 0 -or $dockerOS -ne 'linux') { throw 'Switch Docker Desktop to Linux containers.' }
    & (Join-Path $projectRoot 'docker\init-env.ps1')
    $services = Get-ComposeServices
    $mysqlImageId = & docker image ls --quiet $services.mysql.image
    if ($LASTEXITCODE -ne 0) { throw 'Could not check the local MySQL image.' }
    if (!$mysqlImageId) { Invoke-Checked 'docker' @('compose','build','mysql') }
    Invoke-Checked 'docker' @('compose','create','--no-recreate','--no-build','mysql','redis','minio')

    Write-Host '[3/5] Checking dependency ports and starting containers'
    Confirm-DependencyPorts $services
    Invoke-Checked 'docker' @('compose','up','-d','--no-recreate','--no-build','--wait','--wait-timeout','120','mysql','redis','minio')

    Write-Host '[4/5] Preparing application and migrating the database'
    if (!(Test-Path -LiteralPath $python)) { Invoke-Checked 'uv' @('venv','--python','3.11','.venv') }
    Sync-Dependencies 'requirements.txt' (Join-Path $runDir 'python-lock.sha256') (Test-Path -LiteralPath $python) {
        Invoke-Checked 'uv' @('pip','sync','--python',$python,'requirements.txt')
    }
    'from backend.core.config import getenv; assert getenv("MYSQL_HOST", "127.0.0.1") in {"127.0.0.1", "localhost", "::1"}, "The startup script requires a local MySQL server"' | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Check the local database settings in .env.' }
    Invoke-Checked $python @('-m','alembic','upgrade','head')
    Clear-StartupPort $ApiPort 'FastAPI'
    Clear-StartupPort $WebPort 'Vite preview'

    if (!(Test-FrontendDependencies)) {
        Confirm-FrontendInstallIsIdle
        Invoke-Checked 'npm.cmd' @('--prefix','frontend','ci')
    }
    Invoke-Checked 'npm.cmd' @('--prefix','frontend','run','build')

    Write-Host '[5/5] Starting backend and frontend'
    $env:HOUSE_DEMO_VERIFICATION = '1'
    $env:HOUSE_PROXY_FILES = '1'
    $env:HOUSE_API_ORIGIN = $localApiUrl
    $apiLog = Join-Path $runDir "api-$ApiPort.err.log"
    $webLog = Join-Path $runDir "web-$WebPort.err.log"
    $appDirectory = '"' + $projectRoot + '"'
    Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','backend.main:app','--app-dir',$appDirectory,'--host','127.0.0.1','--port',"$ApiPort") `
        -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runDir "api-$ApiPort.out.log") -RedirectStandardError $apiLog
    Wait-Web "$localApiUrl/api/health" $apiLog
    $viteScript = '"' + (Join-Path $frontend 'node_modules\vite\bin\vite.js') + '"'
    Start-Process -FilePath 'node.exe' -ArgumentList @($viteScript,'preview','--host','127.0.0.1','--port',"$WebPort",'--strictPort') `
        -WorkingDirectory $frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runDir "web-$WebPort.out.log") -RedirectStandardError $webLog
    Wait-Web "$localWebUrl/api/health" $webLog
    Wait-Web "$localWebUrl/" $webLog
    Write-Host "Frontend: $localWebUrl/"
    Write-Host "API docs: $localApiUrl/docs"
    Write-Host "Logs:     $runDir"
    if (!$NoBrowser) { Start-Process "$localWebUrl/" }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    if ($startupLock) { $startupLock.Dispose() }
    Pop-Location
}
