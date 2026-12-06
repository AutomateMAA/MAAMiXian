$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
if (-not (Test-Json -LiteralPath (Join-Path $root 'interface.json') -SchemaFile (Join-Path $root 'schema/interface.schema.json'))) { throw 'Invalid interface' }
# Test-Json uses Decimal and cannot parse the official schema int128 limits.
# Narrow only those unused integer limits for this validator; the source schema stays intact.
$schema = Get-Content (Join-Path $root 'schema/pipeline.schema.json') -Raw
$schema = [regex]::Replace($schema, '("(?:minimum|maximum)"\s*:\s*)(-?)\d{30,}', '${1}${2}79228162514264337593543950335')
foreach ($kind in @('action','recognition')) {
    $custom = Get-Content (Join-Path $root "schema/custom.$kind.schema.json") -Raw | ConvertFrom-Json -AsHashtable
    $custom.Remove('$schema') | Out-Null
    $ref = '"$ref": "./custom.' + $kind + '.schema.json"'
    $schema = $schema.Replace($ref, ('"allOf": [' + ($custom | ConvertTo-Json -Depth 20 -Compress) + ']'))
}
$interface = Get-Content (Join-Path $root 'interface.json') -Raw | ConvertFrom-Json -AsHashtable
if ($interface.icon -and -not (Test-Path -LiteralPath (Join-Path $root $interface.icon) -PathType Leaf)) {
    throw "Missing application icon: $($interface.icon)"
}
$pipeline = @{}
foreach ($file in Get-ChildItem (Join-Path $root 'resource/pipeline') -Filter '*.json' -Recurse) {
    if (-not (Test-Json -LiteralPath $file.FullName -Schema $schema)) { throw "Invalid pipeline: $($file.Name)" }
    $part = Get-Content $file.FullName -Raw | ConvertFrom-Json -AsHashtable
    foreach ($key in $part.Keys) {
        if ($pipeline.ContainsKey($key)) { throw "Duplicate node: $key" }
        $pipeline[$key] = $part[$key]
    }
}
function Test-OptionReferences($owner, $location) {
    foreach ($optionName in $owner.option) {
        if (-not $interface.option.Contains($optionName)) {
            throw "Unknown option '$optionName' in $location"
        }
    }
    if ($owner.pipeline_override) {
        foreach ($nodeName in $owner.pipeline_override.Keys) {
            if (-not $pipeline.ContainsKey($nodeName)) {
                throw "Unknown override node '$nodeName' in $location"
            }
        }
    }
}
foreach ($task in $interface.task) {
    if (-not $pipeline.ContainsKey($task.entry)) { throw "Missing task entry: $($task.entry)" }
    Test-OptionReferences $task $task.name
}
foreach ($option in $interface.option.GetEnumerator()) {
    Test-OptionReferences $option.Value $option.Key
    foreach ($case in $option.Value.cases) {
        Test-OptionReferences $case "$($option.Key)/$($case.name)"
    }
}
foreach ($name in $pipeline.Keys) {
    $node = $pipeline[$name]
    foreach ($next in $node.next) { if (-not $pipeline.ContainsKey($next)) { throw "Missing node: $next" } }
    foreach ($template in @($node.template)) {
        if ($template -and -not (Test-Path -LiteralPath (Join-Path $root "resource/image/$template"))) { throw "Missing template: $name ($template)" }
    }
    if ($node.roi) {
        $r = $node.roi
        if ($r[0] -lt 0 -or $r[1] -lt 0 -or $r[0]+$r[2] -gt 1280 -or $r[1]+$r[3] -gt 720) { throw "Invalid ROI: $name" }
    }
}
Write-Output "PASS: schemas, task entries, option overrides, node references, templates and 720p ROIs ($($pipeline.Count) nodes)."
