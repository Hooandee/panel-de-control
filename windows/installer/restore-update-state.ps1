# Runs as the person (Setup's ExecAsOriginalUser), never elevated: puts back the in-app updater state that the
# companion handed to Setup, since removing the old package deleted its data.
param([Parameter(Mandatory)][string]$State)

$ErrorActionPreference = 'Stop'
$bytes = [Convert]::FromBase64String($State)
if ($bytes.Length -gt 4096) { exit 1 }
[Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json | Out-Null

$package = Get-AppxPackage -Name 'PanelDeControl.Windows'
if (-not $package) { exit 1 }
# Only into the data folder Windows made at registration: one created here would lack the package's ACL.
$data = Join-Path $env:LOCALAPPDATA "Packages\$($package.PackageFamilyName)"
if (-not (Test-Path -LiteralPath $data)) { exit 1 }
$folder = Join-Path $data 'LocalCache\Local\PanelDeControl\updates'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
[IO.File]::WriteAllBytes((Join-Path $folder 'state.json'), $bytes)
