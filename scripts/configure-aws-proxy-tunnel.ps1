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
    [int]$LocalPort = 8765
)

$ErrorActionPreference = "Stop"
$taskName = "NaverStockBot-AwsTunnel"
$repoRoot = Split-Path -Parent $PSScriptRoot
$tunnelScript = Join-Path $PSScriptRoot "start-aws-proxy-tunnel.ps1"
$resolvedKey = (Resolve-Path -LiteralPath $KeyPath -ErrorAction Stop).Path

$existingTask = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existingTask) {
    $replace = Read-Host "$taskName 예약 작업이 이미 있습니다. 교체할까요? (y/N)"
    if ($replace -notmatch "^[Yy]$") {
        Write-Host "기존 AWS 터널 예약 작업을 유지했습니다."
        return
    }
}

$arguments = (
    "-NoProfile -ExecutionPolicy Bypass -File `"$tunnelScript`" " +
    "-GatewayHost `"$GatewayHost`" -KeyPath `"$resolvedKey`" " +
    "-RemoteUser `"$RemoteUser`" -LocalPort $LocalPort"
)
$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument $arguments `
    -WorkingDirectory $repoRoot
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Days 3650)

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Naver Commerce fixed-IP SOCKS tunnel through AWS Lightsail" `
    -Force | Out-Null
Start-ScheduledTask -TaskName $taskName

Write-Host "AWS 고정 IP 터널 예약 작업을 등록하고 시작했습니다."
Write-Host "로컬 프록시: socks5://127.0.0.1:$LocalPort"
