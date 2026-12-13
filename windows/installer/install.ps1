# Installs what Setup unpacked into -Payload: the package dependencies, the widget package and the read-only
# service. Setup runs it elevated in the person's own session, so the package is added for them.
param(
    [Parameter(Mandatory)][string]$Payload,
    [Parameter(Mandatory)][string]$Log
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
. (Join-Path $PSScriptRoot 'PawnIO.ps1')
$packageName = 'PanelDeControl.Windows'
$serviceName = 'PanelDeControlService'
$serviceDir = Join-Path $env:ProgramFiles 'PanelDeControl\Service'

function Write-Step([string]$text) {
    "[$(Get-Date -Format o)] $text" | Out-File -FilePath $Log -Append -Encoding utf8
}

function Test-WebViewRuntime {
    $runtimeId = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
    foreach ($key in @("HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\$runtimeId",
                       "HKCU:\Software\Microsoft\EdgeUpdate\Clients\$runtimeId")) {
        $pv = Get-ItemPropertyValue -LiteralPath $key -Name pv -ErrorAction SilentlyContinue
        if ($pv -and $pv -ne '0.0.0.0') { return $true }
    }
    return $false
}

function Install-WebViewRuntime {
    if (Test-WebViewRuntime) { return }
    $setup = Join-Path $Payload 'MicrosoftEdgeWebview2Setup.exe'
    Invoke-WebRequest -UseBasicParsing -Uri 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' -OutFile $setup
    $signature = Get-AuthenticodeSignature -LiteralPath $setup
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notlike 'CN=Microsoft Corporation,*') {
        throw 'WebView2 bootstrapper publisher verification failed.'
    }
    $process = Start-Process -FilePath $setup -ArgumentList '/silent', '/install' -WindowStyle Hidden -Wait -PassThru
    if (-not (Test-WebViewRuntime)) { throw "WebView2 setup failed ($($process.ExitCode))." }
    Write-Step 'WebView2 installed'
}

function Install-PawnIo {
    if (Test-PawnIoInstalled) {
        Write-Step 'PawnIO is already installed'
        return 0
    }

    $setup = Join-Path $Payload 'PawnIO_setup.exe'
    Assert-PawnIoSetup $setup
    $process = Start-Process -FilePath $setup -ArgumentList '-install', '-silent' -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode -eq 3010) {
        Write-Step 'PawnIO installed; restart required'
        return 3010
    }
    if ($process.ExitCode -ne 0 -or -not (Test-PawnIoInstalled)) {
        throw "PawnIO setup did not register the driver (exit code $($process.ExitCode))."
    }
    Write-Step "PawnIO $pawnIoVersion installed"
    return 0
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
    Install-WebViewRuntime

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

    Get-AppxPackage -Name $packageName | ForEach-Object {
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

    Remove-PanelService
    $pawnIoResult = 0
    try {
        $pawnIoResult = Install-PawnIo
    } catch {
        Write-Step "PawnIO unavailable: $($_.Exception.Message)"
        $pawnIoResult = 2
    }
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
    exit $pawnIoResult
} catch {
    Write-Step "failed: $($_ | Out-String)"
    exit 1
}
