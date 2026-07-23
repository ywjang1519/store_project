[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern("^[A-Za-z0-9.-]+$")]
    [string]$GatewayHost,

    [Parameter(Mandatory)]
    [ValidateNotNullOrEmpty()]
    [string]$KeyPath,

    [ValidatePattern("^[A-Za-z_][A-Za-z0-9_-]*$")]
    [string]$RemoteUser = "ubuntu",

    [ValidateRange(1024, 65535)]
    [int]$LocalPort = 8765,

    [ValidateRange(1, 300)]
    [int]$ReconnectDelaySeconds = 5
)

$ErrorActionPreference = "Stop"
$ssh = Get-Command ssh.exe -ErrorAction SilentlyContinue
if (-not $ssh) {
    throw "Windows OpenSSH Client(ssh.exe)를 찾을 수 없습니다."
}

$resolvedKey = (Resolve-Path -LiteralPath $KeyPath -ErrorAction Stop).Path
$forwardAddress = "127.0.0.1:$LocalPort"
$destination = "$RemoteUser@$GatewayHost"

while ($true) {
    Write-Host "AWS 고정 IP 터널 연결 중: $destination ($forwardAddress)"
    & $ssh.Source `
        -N `
        -T `
        -i $resolvedKey `
        -D $forwardAddress `
        -o "BatchMode=yes" `
        -o "ExitOnForwardFailure=yes" `
        -o "IdentitiesOnly=yes" `
        -o "ServerAliveInterval=30" `
        -o "ServerAliveCountMax=3" `
        -o "StrictHostKeyChecking=yes" `
        $destination

    $exitCode = $LASTEXITCODE
    Write-Warning "AWS 고정 IP 터널이 종료되었습니다(exit=$exitCode). $ReconnectDelaySeconds초 후 다시 연결합니다."
    Start-Sleep -Seconds $ReconnectDelaySeconds
}
