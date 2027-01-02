param([Parameter(Mandatory)][string]$Payload)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
. (Join-Path $PSScriptRoot 'PawnIO.ps1')

$destination = Join-Path $Payload 'PawnIO_setup.exe'
$temp = Join-Path $Payload "PawnIO_setup.$([guid]::NewGuid().ToString('N')).exe"
try {
    Invoke-WebRequest "https://github.com/namazso/PawnIO.Setup/releases/download/$pawnIoVersion/PawnIO_setup.exe" -OutFile $temp
    Assert-PawnIoSetup $temp
    if ((Get-AuthenticodeSignature -LiteralPath $temp).Status -ne 'Valid') {
        throw 'PawnIO setup Authenticode verification failed.'
    }
    Move-Item -LiteralPath $temp -Destination $destination -Force
} finally {
    Remove-Item -LiteralPath $temp -ErrorAction SilentlyContinue
}
