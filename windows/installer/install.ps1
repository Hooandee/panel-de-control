# Installs what Setup unpacked into -Payload: the package dependencies, the widget package and the read-only
# service. Setup runs it elevated in the person's own session, so the package is added for them.
param(
    [Parameter(Mandatory)][string]$Payload,
    [Parameter(Mandatory)][string]$Log
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$packageName = 'PanelDeControl.Windows'
$serviceName = 'PanelDeControlService'
$serviceDir = Join-Path $env:ProgramFiles 'PanelDeControl\Service'

function Write-Step([string]$text) {
    "[$(Get-Date -Format o)] $text" | Out-File -FilePath $Log -Append -Encoding utf8
}

function Remove-PanelService {
    $service = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
    if ($service) {
        if ($service.Status -ne 'Stopped') { Stop-Service -Name $serviceName -Force }
        $deadline = (Get-Date).AddSeconds(15)
        while ((Get-Process -Name 'PanelDeControl.Service' -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 250
        }
        sc.exe delete $serviceName | Out-Null
        $deadline = (Get-Date).AddSeconds(15)
        while ((Get-Service -Name $serviceName -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 250
        }
    }
}

# The updater state is small JSON in a folder the person can write to, while this script runs elevated:
# read and write it only through plain folders, never through a junction or link someone planted there.
function Test-PlainPath([string]$path) {
    $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    return -not $item -or -not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
}

function Read-UpdateState([string]$path) {
    $folder = Split-Path -Parent $path
    while ($folder -and $folder.Length -gt $env:LOCALAPPDATA.Length) {
        if (-not (Test-PlainPath $folder)) { return $null }
        $folder = Split-Path -Parent $folder
    }
    $file = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    if (-not $file -or $file.PSIsContainer -or -not (Test-PlainPath $path) -or $file.Length -gt 4096) { return $null }
    $bytes = [IO.File]::ReadAllBytes($path)
    try { [Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json | Out-Null } catch { return $null }
    return $bytes
}

function Write-UpdateState([string]$packageData, [byte[]]$bytes) {
    $folder = $packageData
    if (-not (Test-PlainPath $folder)) { throw 'package data is a link' }
    foreach ($part in 'LocalCache', 'Local', 'PanelDeControl', 'updates') {
        $folder = Join-Path $folder $part
        if (-not (Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Path $folder | Out-Null }
        if (-not (Test-PlainPath $folder)) { throw "$part is a link" }
    }
    $target = Join-Path $folder 'state.json'
    # CreateNew below never follows a link left in its place.
    if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Force }
    $stream = [IO.File]::Open($target, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $stream.Write($bytes, 0, $bytes.Length) } finally { $stream.Dispose() }
}

try {
    Write-Step "Windows $([Environment]::OSVersion.Version)"

    # The companion holds the old package's files; it restarts on its own when the widget or the
    # service needs it.
    Get-Process -Name 'PanelDeControl.Hardware', 'PanelDeControl.GameBar' -ErrorAction SilentlyContinue | Stop-Process -Force

    foreach ($dependency in Get-ChildItem -Path (Join-Path $Payload 'Dependencies') -File -ErrorAction SilentlyContinue | Where-Object Extension -in '.appx', '.msix') {
        try {
            Add-AppxPackage -Path $dependency.FullName -ForceApplicationShutdown
            Write-Step "dependency $($dependency.Name) installed"
        } catch {
            # Already present (often a newer version in use by other apps): nothing to do.
            Write-Step "dependency $($dependency.Name) skipped: $($_.Exception.Message)"
        }
    }

    # Removing the package deletes its data; the in-app updater's choices and pending update ride along.
    $updateState = $null
    Get-AppxPackage -Name $packageName | ForEach-Object {
        $statePath = Join-Path $env:LOCALAPPDATA "Packages\$($_.PackageFamilyName)\LocalCache\Local\PanelDeControl\updates\state.json"
        if (-not $updateState) { $updateState = Read-UpdateState $statePath }
        Write-Step "removing $($_.PackageFullName)"
        Remove-AppxPackage -Package $_.PackageFullName
    }

    # The package is signed with Panel's own certificate; Windows installs it once that certificate is
    # among this machine's trusted people, which trusts it for app packages only.
    $certificate = Import-Certificate -FilePath (Join-Path $Payload 'PanelDeControl.cer') -CertStoreLocation 'Cert:\LocalMachine\TrustedPeople'
    Write-Step "certificate $($certificate.Thumbprint) trusted"

    $msix = Get-ChildItem -Path $Payload -Filter '*.msix' -File | Select-Object -First 1
    if (-not $msix) { throw 'The widget package is missing from the installer.' }
    Add-AppxPackage -Path $msix.FullName -ForceApplicationShutdown
    $installed = Get-AppxPackage -Name $packageName
    if (-not $installed) { throw 'Windows did not register the widget package.' }
    Write-Step "package $($installed.PackageFullName) installed"
    # Only into the data folder Windows made at registration: one created here would lack the package's ACL.
    $packageData = Join-Path $env:LOCALAPPDATA "Packages\$($installed.PackageFamilyName)"
    if ($updateState -and (Test-Path -LiteralPath $packageData)) {
        try {
            Write-UpdateState $packageData $updateState
            Write-Step 'update state kept'
        } catch {
            Write-Step "update state skipped: $($_.Exception.Message)"
        }
    }

    Remove-PanelService
    if (Test-Path $serviceDir) { Remove-Item -LiteralPath $serviceDir -Recurse -Force }
    New-Item -ItemType Directory -Path $serviceDir -Force | Out-Null
    Copy-Item -Path (Join-Path $Payload 'service\*') -Destination $serviceDir -Recurse -Force
    $binary = Join-Path $serviceDir 'PanelDeControl.Service.exe'
    # The certificate is self-signed: the service trusts only the companion files installed right now.
    & $binary --trust-broker (Join-Path $installed.InstallLocation 'HardwareBroker') | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'The service could not record the companion fingerprint.' }
    Write-Step 'companion fingerprint recorded'
    New-Service -Name $serviceName -BinaryPathName ('"' + $binary + '"') -DisplayName 'Panel de Control' -StartupType Automatic | Out-Null
    Start-Service -Name $serviceName
    Write-Step "service $((Get-Service -Name $serviceName).Status)"

    # Game Bar keeps the widget list it read at start; a restart makes it list the new package.
    Get-Process GameBar, GameBarFTServer, XboxGameBarWidgets -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Write-Step 'done'
    exit 0
} catch {
    Write-Step "failed: $($_ | Out-String)"
    exit 1
}
