param([Parameter(Mandatory)][string]$Blender)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$Blender = (Resolve-Path -LiteralPath $Blender).Path
Push-Location $root
try {
    & $Blender --background --factory-startup --python-exit-code 1 --python tests/blender_integration.py
    if ($LASTEXITCODE -ne 0) { throw 'Blender integration tests failed' }
} finally {
    Pop-Location
}
