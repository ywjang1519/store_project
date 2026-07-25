[CmdletBinding()]
param(
    [string]$PythonExecutable = "",
    [string]$DataDir = "",
    [string]$DailyTime = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvDir = Join-Path $RepoRoot ".venv"
$EnvFile = Join-Path $RepoRoot ".env"
$RuntimeLock = Join-Path $RepoRoot "requirements.lock"

function Resolve-Python311 {
    param([string]$Requested)

    $candidates = @()
    if ($Requested) { $candidates += $Requested }
    $candidates += @("python3.13", "python3.12", "python3.11", "python")

    foreach ($candidate in $candidates) {
        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if (-not $command) { continue }
        $version = & $command.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
        if ($LASTEXITCODE -eq 0 -and [version]$version -ge [version]"3.11") {
            return $command.Source
        }
    }
    throw "Python 3.11 이상을 찾지 못했습니다. -PythonExecutable로 python.exe 경로를 지정하세요."
}

function Read-SecretValue {
    param([string]$Prompt)

    $secure = Read-Host $Prompt -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    }
}

function Write-EnvironmentFile {
    param([string]$Path, [string]$StockDataDir)

    $naverClientId = Read-Host "네이버 Client ID"
    $naverClientSecret = Read-SecretValue "네이버 Client Secret"
    $naverProxyUrl = Read-Host "네이버 API 프록시 URL (미사용 시 Enter)"
    $slackBotToken = Read-SecretValue "Slack Bot Token (xoxb-)"
    $slackAppToken = Read-SecretValue "Slack App Token (xapp-)"
    $slackChannelId = Read-Host "Slack 알림 채널 ID"
    $initialAdmins = Read-Host "최초 관리자 Slack 사용자 ID (여러 명은 쉼표 구분)"

    $lines = @(
        "NAVER_CLIENT_ID=$naverClientId"
        "NAVER_CLIENT_SECRET=$naverClientSecret"
        "NAVER_PROXY_URL=$naverProxyUrl"
        "SLACK_BOT_TOKEN=$slackBotToken"
        "SLACK_APP_TOKEN=$slackAppToken"
        "SLACK_CHANNEL_ID=$slackChannelId"
        "STOCK_DATA_DIR=$StockDataDir"
        "INITIAL_ADMIN_IDS=$initialAdmins"
        "STOCK_TIMEZONE=Asia/Seoul"
        "API_RETRY_ATTEMPTS=3"
        "API_RETRY_BASE_SECONDS=1.0"
        "LOG_LEVEL=INFO"
    )
    Set-Content -LiteralPath $Path -Value $lines -Encoding UTF8
}

$python = Resolve-Python311 -Requested $PythonExecutable
Write-Host "Python: $python"

if (-not (Test-Path -LiteralPath $RuntimeLock)) {
    throw "해시 잠금 파일을 찾을 수 없습니다: $RuntimeLock"
}
if (-not (Test-Path -LiteralPath $VenvDir)) {
    & $python -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) {
        throw "가상환경을 만들지 못했습니다."
    }
}
$venvPython = Join-Path $VenvDir "Scripts\python.exe"
& $venvPython -m pip install --require-hashes --only-binary=:all: -r $RuntimeLock
if ($LASTEXITCODE -ne 0) {
    throw "해시 잠금 런타임 의존성을 설치하지 못했습니다."
}
& $venvPython -m pip install --no-deps --no-build-isolation -e $RepoRoot
if ($LASTEXITCODE -ne 0) {
    throw "로컬 애플리케이션을 설치하지 못했습니다."
}

if (-not $DataDir) {
    $oneDriveRoot = if ($env:OneDrive) { $env:OneDrive } else { Join-Path $env:USERPROFILE "OneDrive" }
    $defaultDataDir = Join-Path $oneDriveRoot "NaverStockBot"
    $enteredDataDir = Read-Host "OneDrive 데이터 폴더 [$defaultDataDir]"
    $DataDir = if ($enteredDataDir) { $enteredDataDir } else { $defaultDataDir }
}
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DataDir "backups") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DataDir "logs") | Out-Null

if (Test-Path -LiteralPath $EnvFile) {
    $replace = Read-Host ".env가 이미 있습니다. 덮어쓸까요? (y/N)"
    if ($replace -match "^[Yy]$") {
        Write-EnvironmentFile -Path $EnvFile -StockDataDir $DataDir
    }
}
else {
    Write-EnvironmentFile -Path $EnvFile -StockDataDir $DataDir
}


& $venvPython -m naver_stock_bot --doctor --env-file $EnvFile
if ($LASTEXITCODE -ne 0) {
    throw "설치 후 진단에 실패했습니다."
}

$serveArgs = "-m naver_stock_bot --serve --env-file `"$EnvFile`""
$serveAction = New-ScheduledTaskAction -Execute $venvPython -Argument $serveArgs -WorkingDirectory $RepoRoot
$serveTrigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 3650)
Register-ScheduledTask -TaskName "NaverStockBot-Slack" -Action $serveAction -Trigger $serveTrigger -Settings $settings -Description "Naver Stock Slack Socket Mode bot" -Force | Out-Null
Start-ScheduledTask -TaskName "NaverStockBot-Slack"

if (-not $DailyTime) {
    $DailyTime = Read-Host "매일 재고 점검 시각 (HH:mm, 미정이면 Enter)"
}
if ($DailyTime) {
    & (Join-Path $PSScriptRoot "configure-schedule.ps1") -DailyTime $DailyTime -PythonExecutable $venvPython -EnvFile $EnvFile
}

Write-Host "설치가 완료되었습니다. Slack 봇이 시작되었으며 Windows 로그인 시 자동 실행됩니다."
