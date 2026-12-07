param([string]$RuntimePath)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
if (-not $RuntimePath) {
    $workspace = Split-Path (Split-Path $projectRoot -Parent) -Parent
    $RuntimePath = Join-Path $workspace 'work/MaaMiXian-runtime'
}
$RuntimePath = [IO.Path]::GetFullPath($RuntimePath)
$exe = Join-Path $RuntimePath 'MaaMiXian.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw 'Local runtime missing; see docs/runtime.md.' }
$running = Get-Process -Name MaaMiXian -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }
if ($running) { Write-Output 'MaaMiXian is already running. Close it before synchronizing resource edits.'; exit 0 }
Copy-Item -LiteralPath (Join-Path $projectRoot 'interface.json') -Destination $RuntimePath -Force
Copy-Item -LiteralPath (Join-Path $projectRoot 'resource') -Destination $RuntimePath -Recurse -Force
Copy-Item -LiteralPath (Join-Path $projectRoot 'agent') -Destination $RuntimePath -Recurse -Force
Copy-Item -LiteralPath (Join-Path $projectRoot 'Assets') -Destination $RuntimePath -Recurse -Force
& (Join-Path $RuntimePath 'python/python.exe') -X utf8 (Join-Path $PSScriptRoot 'configure_profiles.py') $RuntimePath
if ($LASTEXITCODE -ne 0) { throw 'Could not configure MaaMiXian profiles.' }
Start-Process -FilePath $exe -WorkingDirectory $RuntimePath
