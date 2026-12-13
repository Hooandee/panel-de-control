$pawnIoVersion = '2.2.0'
$pawnIoSha256 = '1f519a22e47187f70a1379a48ca604981c4fcf694f4e65b734aaa74a9fba3032'

function Assert-PawnIoSetup([string]$Path) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $pawnIoSha256) {
        throw 'PawnIO setup SHA-256 verification failed.'
    }
}

function Test-PawnIoInstalled {
    foreach ($view in 'Registry64', 'Registry32') {
        $root = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine', $view)
        try {
            $key = $root.OpenSubKey('SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO')
            if ($null -ne $key) {
                try {
                    $installed = $null
                    if ([version]::TryParse($key.GetValue('DisplayVersion'), [ref]$installed)) {
                        return $true
                    }
                } finally {
                    $key.Dispose()
                }
            }
        } finally {
            $root.Dispose()
        }
    }
    return $false
}
