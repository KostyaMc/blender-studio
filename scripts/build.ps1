param([Parameter(Mandatory)][string]$Blender)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$Blender = (Resolve-Path -LiteralPath $Blender).Path
$dist = Join-Path $root 'dist'
New-Item -ItemType Directory -Force -Path $dist | Out-Null
& $Blender --background --factory-startup --command extension build --source-dir (Join-Path $root 'addon') --output-dir $dist
if ($LASTEXITCODE -ne 0) { throw 'Extension build failed' }
$manifest = Get-Content -Raw (Join-Path $root 'addon/blender_manifest.toml')
if ($manifest -notmatch '(?m)^version = "([^"]+)"') { throw 'Extension version is missing' }
$archive = Join-Path $dist "blender_ai_studio-$($Matches[1]).zip"
& $Blender --background --factory-startup --command extension validate $archive
if ($LASTEXITCODE -ne 0) { throw 'Extension validation failed' }
