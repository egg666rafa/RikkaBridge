[CmdletBinding()]
param(
    [ValidateSet('Start','Setup','Check','Verify','Open','Pair','Replay','Benchmark')]
    [string]$Action = 'Start',
    [ValidateSet('demo','owner','support','engineer','reviewer')]
    [string]$Role = 'demo',
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Push-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$local = Join-Path $PSScriptRoot '.local'
$base = 'http://127.0.0.1:18940'
$previousTemp = $env:TEMP
$previousTmp = $env:TMP
$previousCache = $env:PIP_CACHE_DIR
$previousNpm = $env:npm_config_cache

function Invoke-DeskPython {
    & $python -B -X utf8 @args
    if ($LASTEXITCODE -ne 0) { throw "Python failed ($LASTEXITCODE)." }
}
function Start-DeskDatabase {
    docker compose --env-file .local/db.env up -d --wait db
    if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and check the database container.' }
}
function Open-DeskWorkspace {
    if ($Role -eq 'demo') {
        Start-Process -FilePath "$base/"
    } else {
        Invoke-DeskPython -m desk.access --role $Role
    }
}
function Test-DeskServer {
    $health = Invoke-RestMethod -Uri "$base/api/health" -NoProxy -TimeoutSec 8
    if ($health.service -ne 'RikkaSupport' -or $health.status -ne 'ok' -or -not $health.worker -or $health.public_cases -lt 1) {
        throw 'The local workbench did not report a ready database, index and worker.'
    }
    Write-Host "Web OK $base/ - $($health.public_cases) public titles"
}

try {
    if ($Action -eq 'Setup') {
        New-Item -ItemType Directory -Force -Path $local | Out-Null
        $env:TEMP = $local
        $env:TMP = $local
        if (-not $env:PIP_CACHE_DIR) { $env:PIP_CACHE_DIR = Join-Path $local 'pip-cache' }
        if (-not $env:npm_config_cache) { $env:npm_config_cache = Join-Path $local 'npm-cache' }
        if (-not (Test-Path -LiteralPath $python)) { py -3.12 -m venv .venv }
        uv export --frozen --no-emit-project --no-header --format requirements-txt | Set-Content -LiteralPath .local/requirements.txt -Encoding utf8
        if ($LASTEXITCODE -ne 0) { throw 'uv export failed.' }
        Invoke-DeskPython -m pip install --disable-pip-version-check --require-hashes --only-binary=:all: -r .local/requirements.txt
        Invoke-DeskPython -m pip check
        npm.cmd --prefix web ci --no-fund --no-audit --prefer-offline
        npm.cmd --prefix web run build
        if (-not (Test-Path -LiteralPath .local/db.env)) {
            $password = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
            Set-Content -LiteralPath .local/db.env -Value "DESK_PASSWORD=$password" -Encoding ascii
        }
        Start-DeskDatabase
        Invoke-DeskPython -m research.bootstrap
        Invoke-DeskPython -m research.index
        Invoke-DeskPython -m desk.demo
        Write-Host 'Setup complete. Run .\run.ps1 Start.'
        return
    }
    if (-not (Test-Path -LiteralPath $python)) { throw 'Run .\run.ps1 Setup first.' }
    switch ($Action) {
        'Start' {
            if (-not (Test-Path -LiteralPath web/dist/index.html)) { throw 'Run .\run.ps1 Setup first.' }
            if (Get-NetTCPConnection -State Listen -LocalPort 18940 -ErrorAction SilentlyContinue) {
                Test-DeskServer
                if (-not $NoBrowser) { Open-DeskWorkspace }
                return
            }
            Start-DeskDatabase
            if ($NoBrowser) { Invoke-DeskPython -m desk.serve }
            else { Invoke-DeskPython -m desk.serve --open $Role }
        }
        'Open' {
            Test-DeskServer
            Open-DeskWorkspace
        }
        'Check' {
            Test-DeskServer
            Invoke-DeskPython -m desk.bridge check
            Invoke-DeskPython -m research.verify
        }
        'Verify' {
            Start-DeskDatabase
            Invoke-DeskPython -m research.acceptance
        }
        'Replay' {
            Start-DeskDatabase
            Invoke-DeskPython -m research.replay
            Invoke-DeskPython -m research.agent_eval
            Invoke-DeskPython -m research.verify
        }
        'Benchmark' {
            Start-DeskDatabase
            Invoke-DeskPython -m research.benchmark
        }
        'Pair' { Invoke-DeskPython -m desk.bridge pair }
    }
} finally {
    $env:TEMP = $previousTemp
    $env:TMP = $previousTmp
    $env:PIP_CACHE_DIR = $previousCache
    $env:npm_config_cache = $previousNpm
    Pop-Location
}
