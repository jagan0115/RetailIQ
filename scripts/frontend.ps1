#Requires -Version 5.1
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$frontend = Join-Path (Split-Path -Parent $PSScriptRoot) 'frontend'
Push-Location -LiteralPath $frontend
try {
    if (-not (Test-Path -LiteralPath 'node_modules\.bin\vite.cmd' -PathType Leaf)) {
        throw 'Missing frontend dependencies. Run .\scripts\setup.ps1 first.'
    }
    & npm.cmd run dev
    if ($LASTEXITCODE -ne 0) { throw "Vite stopped (exit $LASTEXITCODE)." }
}
finally {
    Pop-Location
}
