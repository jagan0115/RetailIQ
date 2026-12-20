#Requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('demo', 'uci')]
    [string]$Source = 'demo',
    [switch]$Replace
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$oldPythonPath = $env:PYTHONPATH
$oldPythonUtf8 = $env:PYTHONUTF8

# PowerShell 5 does not throw on native command errors by default.
function Invoke-RetailSetupStep {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Program $($Arguments -join ' ') failed (exit $LASTEXITCODE)."
    }
}

Push-Location -LiteralPath $root
try {
    $env:PYTHONPATH = Join-Path $root 'backend'
    $env:PYTHONUTF8 = '1'
    $python = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        Invoke-RetailSetupStep 'python.exe' @('-m', 'venv', '.venv')
    }
    Write-Host 'Checking installed runtimes. Recommended: Python 3.13 and Node.js 24.'
    Invoke-RetailSetupStep $python @('--version')
    Invoke-RetailSetupStep 'node.exe' @('--version')
    Invoke-RetailSetupStep $python @('-m', 'pip', 'install', '--only-binary=:all:', '-r', 'backend\requirements.lock')
    Invoke-RetailSetupStep $python @('-m', 'pip', 'check')
    Invoke-RetailSetupStep 'npm.cmd' @('ci', '--prefix', 'frontend', '--no-fund', '--no-audit')
    Invoke-RetailSetupStep $python @('scripts\configure.py')
    Invoke-RetailSetupStep $python @('-m', 'alembic', '-c', 'backend\alembic.ini', 'upgrade', 'head')
    $seed = @('-m', 'app.seed', '--source', $Source.ToLowerInvariant())
    if ($Replace) { $seed += '--replace' }
    Invoke-RetailSetupStep $python $seed
    Write-Host 'Ready. Start .\scripts\backend.ps1 and .\scripts\frontend.ps1 in separate terminals.'
}
finally {
    $env:PYTHONPATH = $oldPythonPath
    $env:PYTHONUTF8 = $oldPythonUtf8
    Pop-Location
}
