#requires -Version 7.0
param([string]$ClientArchive, [string]$PythonArchive, [string]$OcrPath)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$ProgressPreference = 'SilentlyContinue'
$root = Split-Path $PSScriptRoot -Parent
$version = (Get-Content -LiteralPath "$root/interface.json" -Raw | ConvertFrom-Json).version
$dist = Join-Path $root 'dist'
$work = Join-Path $dist ('portable-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$clientVersion = 'v2.16.3-beta.1'
$pythonVersion = '3.13.14'
$clientSource = "https://github.com/MaaXYZ/MFAAvalonia/releases/tag/$clientVersion"
$clientZip = "https://github.com/MaaXYZ/MFAAvalonia/releases/download/$clientVersion/MFAAvalonia-$clientVersion-win-x64.zip"
$pythonZip = "https://www.python.org/ftp/python/$pythonVersion/python-$pythonVersion-embed-amd64.zip"
try {
    if (-not $ClientArchive) {
        $ClientArchive = Join-Path $work 'mfaa.zip'
        Invoke-WebRequest -Uri $clientZip -OutFile $ClientArchive
    }
    if (-not $PythonArchive) {
        $PythonArchive = Join-Path $work 'python.zip'
        Invoke-WebRequest -Uri $pythonZip -OutFile $PythonArchive
    }
    Expand-Archive -LiteralPath $ClientArchive -DestinationPath "$work/client"
    $executables = @(Get-ChildItem -LiteralPath "$work/client" -Recurse -File -Filter MFAAvalonia.exe)
    if ($executables.Count -ne 1) { throw 'Expected exactly one MFAAvalonia.exe in the official runtime ZIP.' }
    $client = $executables[0].Directory.FullName
    $app = Join-Path $work 'MaaMiXian'
    New-Item -ItemType Directory -Path $app | Out-Null
    $exclude = @('backup','config','debug','logs','temp','python','.agent-python','agent','resource','interface.json')
    foreach ($item in Get-ChildItem -LiteralPath $client -Force) {
        if ($item.Name -notin $exclude) {
            Copy-Item -LiteralPath $item.FullName -Destination $app -Recurse -Force
        }
    }
    Rename-Item -LiteralPath "$app/MFAAvalonia.exe" -NewName 'MaaMiXian.exe'
    $project = "MaaMiXian-v$version-project.zip"
    Expand-Archive -LiteralPath "$dist/$project" -DestinationPath "$work/project"
    foreach ($name in @('agent','resource','Assets','interface.json','README.md','THIRD_PARTY_NOTICES.md','docs','requirements.txt')) {
        Copy-Item -LiteralPath "$work/project/$name" -Destination $app -Recurse -Force
    }
    if (Test-Path -LiteralPath "$work/project/LICENSE") {
        Copy-Item -LiteralPath "$work/project/LICENSE" -Destination "$app/LICENSE-MaaMiXian.txt"
    }
    Copy-Item -LiteralPath "$app/Assets/logo.ico" -Destination "$app/logo.ico" -Force
    & python "$PSScriptRoot/embed_exe_icon.py" "$app/MaaMiXian.exe" "$app/logo.ico"

    Expand-Archive -LiteralPath $PythonArchive -DestinationPath "$app/python"
    @('python313.zip', '.', 'Lib/site-packages', 'import site') |
        Set-Content -LiteralPath "$app/python/python313._pth" -Encoding ascii
    & python -m pip install --only-binary=:all: --platform win_amd64 --implementation cp --python-version 3.13 -r "$app/requirements.txt" --target "$app/python/Lib/site-packages"

    $ocr = Join-Path $app 'resource/model/ocr'
    New-Item -ItemType Directory -Path $ocr -Force | Out-Null
    $hashes = @{
        'det.onnx' = '66C0F34CAAF432553710FD9973A7134D8CF924DB7109310C3D2562DCC39B209D'
        'rec.onnx' = '7DCF6298D77D2A6EB44C1EBEED990826CA895A9C68D955A3EACE00763D052949'
        # Upstream uses LF; Windows checkouts may use CRLF.
        'keys.txt' = @(
            'B5F2BFE2BDD9448429E3E82B51C789775D9B42F2403D082B00662EB77E401C5D'
            '769E7FA79BB297B5F18D8DBD149E364A45BC61F2B3F574E5EA836F0B261C23A6'
        )
    }
    foreach ($name in $hashes.Keys) {
        $file = Join-Path $ocr $name
        if ($OcrPath) {
            Copy-Item -LiteralPath (Join-Path $OcrPath $name) -Destination $file
        } else {
            Invoke-WebRequest -Uri "https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v6/small/$name" -OutFile $file
        }
        if ((Get-FileHash -LiteralPath $file).Hash -notin $hashes[$name]) { throw "Unexpected OCR checksum: $name" }
    }
    $notices = Join-Path $app 'upstream-licenses'
    New-Item -ItemType Directory -Path $notices -Force | Out-Null
    Invoke-WebRequest "https://raw.githubusercontent.com/MaaXYZ/MFAAvalonia/$clientVersion/LICENSE" -OutFile "$notices/MFAAvalonia-GPL-3.0.txt"
    Invoke-WebRequest 'https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/LICENSE' -OutFile "$notices/MaaCommonAssets-MIT.txt"
    Invoke-WebRequest 'https://raw.githubusercontent.com/PaddlePaddle/PaddleOCR/main/LICENSE' -OutFile "$notices/PaddleOCR-Apache-2.0.txt"
    @(
        "MFAAvalonia binaries and corresponding upstream source: $clientSource"
        'MaaFramework releases and corresponding source: https://github.com/MaaXYZ/MaaFramework/releases'
        "Python runtime and corresponding source: https://www.python.org/downloads/release/python-$($pythonVersion.Replace('.',''))/"
        'OCR assets and source: https://github.com/MaaXYZ/MaaCommonAssets/tree/main/OCR/ppocr_v6/small'
    ) | Set-Content -LiteralPath "$notices/SOURCES.txt" -Encoding utf8
    Push-Location -LiteralPath $app
    try { & ./python/python.exe -B -X utf8 ./agent/main.py --check }
    finally { Pop-Location }
    & python -X utf8 "$work/project/tools/configure_profiles.py" $app
    $archive = Join-Path $dist "MaaMiXian-v$version-win-x64-MFAA.zip"
    if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
    [IO.Compression.ZipFile]::CreateFromDirectory($app, $archive)
    $hash = (Get-FileHash -LiteralPath $archive).Hash.ToLowerInvariant()
    "$hash  $([IO.Path]::GetFileName($archive))" | Set-Content -LiteralPath "$archive.sha256" -Encoding ascii
} catch {
    if ($env:GITHUB_ACTIONS -eq 'true') {
        $message = $_.Exception.Message.Replace('%', '%25').Replace("`r", '%0D').Replace("`n", '%0A')
        Write-Host "::error file=tools/package-portable.ps1,title=Portable package failed::$message"
    }
    throw
} finally {
    $checked = (Resolve-Path -LiteralPath $work).Path
    $prefix = (Resolve-Path -LiteralPath $dist).Path + [IO.Path]::DirectorySeparatorChar
    if ($checked.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        Remove-Item -LiteralPath $checked -Recurse -Force
    }
}
