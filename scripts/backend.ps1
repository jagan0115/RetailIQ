#Requires -Version 5.1
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Missing Python environment. Run .\scripts\setup.ps1 first.'
}

$oldPythonUtf8 = $env:PYTHONUTF8
Push-Location -LiteralPath $root
try {
    $env:PYTHONUTF8 = '1'
    & $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
    if ($LASTEXITCODE -ne 0) { throw "API stopped (exit $LASTEXITCODE)." }
}
finally {
    $env:PYTHONUTF8 = $oldPythonUtf8
    Pop-Location
}
