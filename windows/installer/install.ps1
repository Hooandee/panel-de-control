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
$receiptKey = 'HKEY_CURRENT_USER\Software\Hooandee\PanelDeControl'

function Get-InstallKind($previous, [version]$current, [bool]$known) {
    if ($previous) {
        if ([version]$previous.Version -lt $current) { return 'update' }
        if ([version]$previous.Version -gt $current) { return 'downgrade' }
        return 'repair'
    }
    if ($known) { return 'reinstall' }
    return 'fresh'
}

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

    # The package is signed with Panel's own certificate; Windows installs it once that certificate is
    # among this machine's trusted people, which trusts it for app packages only.
    $certificate = Import-Certificate -FilePath (Join-Path $Payload 'PanelDeControl.cer') -CertStoreLocation 'Cert:\LocalMachine\TrustedPeople'
    Write-Step "certificate $($certificate.Thumbprint) trusted"

    $msix = Get-ChildItem -Path $Payload -Filter '*.msix' -File | Select-Object -First 1
    if (-not $msix) { throw 'The widget package is missing from the installer.' }
    try {
        $previous = Get-AppxPackage -Name $packageName -ErrorAction Stop
        $known = [bool][Microsoft.Win32.Registry]::GetValue($receiptKey, 'Install', $null) -or
            (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'PanelDeControl'))
        $baselineKnown = $true
    } catch { $baselineKnown = $false }
    # Update in place: removing the package first deletes LocalSettings, LocalState and LocalCache.
    Add-AppxPackage -Path $msix.FullName -ForceApplicationShutdown
    $installed = Get-AppxPackage -Name $packageName
    if (-not $installed) { throw 'Windows did not register the widget package.' }
    Write-Step "package $($installed.PackageFullName) installed"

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
    try {
        if ($baselineKnown) {
            $kind = Get-InstallKind $previous $installed.Version $known
            $month = [DateTime]::UtcNow.ToString('yyyy-MM', [Globalization.CultureInfo]::InvariantCulture)
            [Microsoft.Win32.Registry]::SetValue($receiptKey, 'Install', "$($installed.Version)|$month|$kind")
            [Microsoft.Win32.Registry]::SetValue($receiptKey, 'ReportedInstall', '')
            [Microsoft.Win32.Registry]::SetValue($receiptKey, 'ReportedTestInstall', '')
        }
    } catch { Write-Step 'installation receipt unavailable' }
    Write-Step 'done'
    exit 0
} catch {
    Write-Step "failed: $($_ | Out-String)"
    exit 1
}
