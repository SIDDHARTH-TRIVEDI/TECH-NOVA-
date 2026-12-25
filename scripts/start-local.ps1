# Runs the app without Docker: SQLite, and the development ledger, which is not a blockchain. Ctrl+C stops it.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'Node.js 22 or newer is needed.' }
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { throw 'Port 8000 is already in use. Stop the program that uses it first.' }
& (Join-Path $PSScriptRoot 'setup.ps1')

if (-not (Test-Path $python)) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv (Join-Path $backend '.venv') } else { python -m venv (Join-Path $backend '.venv') }
}
& $python -c 'import sys; sys.exit(sys.version_info < (3, 12))'
if ($LASTEXITCODE) { throw 'Python 3.12 or newer is needed. Install it, delete backend\.venv and try again, or use Docker.' }
& $python -m pip install --quiet --disable-pip-version-check -r (Join-Path $backend 'requirements.txt')
if ($LASTEXITCODE) { throw 'The Python packages could not be installed.' }
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Push-Location $frontend
    try { npm.cmd ci --no-audit --no-fund; if ($LASTEXITCODE) { throw 'The Node packages could not be installed.' } } finally { Pop-Location }
}

$api = Start-Process $python -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 8000' -WorkingDirectory $backend -NoNewWindow -PassThru
Push-Location $frontend
try {
    Write-Host 'Open http://127.0.0.1:5173 (API documentation: http://127.0.0.1:8000/api/docs)'
    npm.cmd run dev
} finally {
    Pop-Location
    # The virtual environment starts Python as a child process, so the whole tree is stopped.
    if (-not $api.HasExited) { taskkill.exe /PID $api.Id /T /F | Out-Null }
}
