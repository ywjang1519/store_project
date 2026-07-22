[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern("^([01]\d|2[0-3]):[0-5]\d$")]
    [string]$DailyTime,
    [string]$PythonExecutable = "",
    [string]$EnvFile = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) {
    $PythonExecutable = Join-Path $RepoRoot ".venv\Scripts\python.exe"
}
if (-not $EnvFile) {
    $EnvFile = Join-Path $RepoRoot ".env"
}
if (-not (Test-Path -LiteralPath $PythonExecutable)) {
    throw "가상환경 Python을 찾을 수 없습니다: $PythonExecutable"
}

$arguments = "-m naver_stock_bot --check-now --env-file `"$EnvFile`""
$action = New-ScheduledTaskAction -Execute $PythonExecutable -Argument $arguments -WorkingDirectory $RepoRoot
$trigger = New-ScheduledTaskTrigger -Daily -At $DailyTime
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName "NaverStockBot-DailyCheck" -Action $action -Trigger $trigger -Settings $settings -Description "Daily read-only Naver inventory check" -Force | Out-Null
Write-Host "매일 $DailyTime 재고 점검 작업을 등록했습니다."

