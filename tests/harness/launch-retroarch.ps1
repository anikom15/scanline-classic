$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
$configPath = Join-Path $root ".vscode/retroarch.local.json"

$config = Get-Content $configPath -Raw |
    ConvertFrom-Json

foreach ($path in @(
    $config.retroarch,
    $config.core,
    $config.rom
)) {
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "File not found: $path"
    }
}

& $config.retroarch `
    -L $config.core `
    $config.rom