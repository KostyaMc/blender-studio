param([Parameter(Mandatory)][string]$Blender)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$Blender = (Resolve-Path -LiteralPath $Blender).Path
Push-Location $root
try {
    foreach ($test in @('tests/blender_integration.py', 'tests/blender_characters.py')) {
        & $Blender --background --factory-startup --python-exit-code 1 --python $test
        if ($LASTEXITCODE -ne 0) { throw "Blender tests failed: $test" }
    }
} finally {
    Pop-Location
}
