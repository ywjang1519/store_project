[CmdletBinding()]
param(
    [switch]$RemoveVirtualEnvironment,
    [switch]$RemoveLocalConfig
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
foreach ($taskName in @("NaverStockBot-Slack", "NaverStockBot-DailyCheck")) {
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    }
}

if ($RemoveVirtualEnvironment) {
    $venv = (Resolve-Path -LiteralPath (Join-Path $RepoRoot ".venv") -ErrorAction SilentlyContinue).Path
    if ($venv -and $venv.StartsWith($RepoRoot, [StringComparison]::OrdinalIgnoreCase)) {
        Remove-Item -LiteralPath $venv -Recurse -Force
    }
}
if ($RemoveLocalConfig) {
    $envFile = Join-Path $RepoRoot ".env"
    if (Test-Path -LiteralPath $envFile) {
        Remove-Item -LiteralPath $envFile -Force
    }
}

Write-Host "예약 작업을 제거했습니다. OneDrive 데이터와 백업은 보존했습니다."

