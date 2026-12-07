#requires -Version 7.0
param(
    [Parameter(Mandatory)][string]$ClientPath,
    [string]$OcrPath
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$client = (Resolve-Path -LiteralPath $ClientPath).Path
$exe = Join-Path $client 'MFAAvalonia.exe'
$native = Join-Path $client 'runtimes/win-x64/native'
foreach ($file in @($exe, (Join-Path $native 'MaaAgentServer.dll'), (Join-Path $native 'MaaFramework.dll'))) {
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        throw "Missing $file. Extract the official MFAAvalonia Windows x64 release first."
    }
}
if ($root -eq $client) { throw 'Extract MaaMiXian and MFAAvalonia to separate directories.' }
if (Get-Process -Name MFAAvalonia -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) {
    throw 'Close MFAAvalonia before installing.'
}
$piPath = Join-Path $client 'interface.json'
if (Test-Path -LiteralPath $piPath) {
    $existing = Get-Content -LiteralPath $piPath -Raw | ConvertFrom-Json
    if ($existing.name -ne 'MaaMiXian') { throw 'Use a clean MFAAvalonia directory for MaaMiXian.' }
}

& py -3.13 -c "import sys; assert sys.platform == 'win32' and sys.maxsize > 2**32"
if ($LASTEXITCODE -ne 0) { throw 'Install 64-bit Python 3.13 with the Windows py launcher.' }

$ocrFiles = [ordered]@{
    'det.onnx' = '66C0F34CAAF432553710FD9973A7134D8CF924DB7109310C3D2562DCC39B209D'
    'rec.onnx' = '7DCF6298D77D2A6EB44C1EBEED990826CA895A9C68D955A3EACE00763D052949'
    'keys.txt' = @(
        'B5F2BFE2BDD9448429E3E82B51C789775D9B42F2403D082B00662EB77E401C5D'
        '769E7FA79BB297B5F18D8DBD149E364A45BC61F2B3F574E5EA836F0B261C23A6'
    )
}
$staging = (New-TemporaryFile).FullName
Remove-Item -LiteralPath $staging
New-Item -Path $staging -ItemType Directory | Out-Null
try {
    foreach ($name in $ocrFiles.Keys) {
        $download = Join-Path $staging $name
        if ($OcrPath) {
            Copy-Item -LiteralPath (Join-Path $OcrPath $name) -Destination $download
        } else {
            Invoke-WebRequest -Uri "https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v6/small/$name" -OutFile $download
        }
        if ((Get-FileHash -LiteralPath $download).Hash -notin $ocrFiles[$name]) {
            throw "Unexpected OCR file checksum: $name"
        }
    }

    $environment = Join-Path $client '.agent-python'
    & py -3.13 -m venv $environment
    if ($LASTEXITCODE -ne 0) { throw 'Failed to create the Agent Python environment.' }
    $python = Join-Path $environment 'Scripts/python.exe'
    & $python -m pip install --only-binary=:all: -r (Join-Path $root 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Failed to install the Agent Python requirements.' }

    foreach ($directory in @('agent', 'resource', 'Assets')) {
        Copy-Item -LiteralPath (Join-Path $root $directory) -Destination $client -Recurse -Force
    }
    $ocr = Join-Path $client 'resource/model/ocr'
    New-Item -Path $ocr -ItemType Directory -Force | Out-Null
    foreach ($name in $ocrFiles.Keys) {
        Copy-Item -LiteralPath (Join-Path $staging $name) -Destination $ocr -Force
    }
    & $python -X utf8 (Join-Path $client 'agent/main.py') --check
    if ($LASTEXITCODE -ne 0) { throw 'Agent could not load the client native libraries.' }

    $interface = Get-Content -LiteralPath (Join-Path $root 'interface.json') -Raw | ConvertFrom-Json -AsHashtable
    $interface.agent.child_exec = './.agent-python/Scripts/python.exe'
    $interface | ConvertTo-Json -Depth 100 | Set-Content -LiteralPath $piPath -Encoding utf8
    & $python -X utf8 (Join-Path $PSScriptRoot 'configure_profiles.py') $client
    if ($LASTEXITCODE -ne 0) { throw 'Could not configure MaaMiXian profiles.' }
    Write-Output "Installed MaaMiXian. Start: $exe"
} finally {
    foreach ($name in $ocrFiles.Keys) {
        $download = Join-Path $staging $name
        if (Test-Path -LiteralPath $download) { Remove-Item -LiteralPath $download }
    }
    Remove-Item -LiteralPath $staging
}
