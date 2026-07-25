[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvDir = Join-Path $RepoRoot ".venv"
$PythonExecutable = Join-Path $VenvDir "Scripts\python.exe"
$RuntimeLock = Join-Path $RepoRoot "requirements.lock"
$DevLock = Join-Path $RepoRoot "requirements-dev.lock"
$EnvFile = Join-Path $RepoRoot ".env"
$BackupVenv = Join-Path $RepoRoot ".venv-update-backup"

if (
    -not (Test-Path -LiteralPath $VenvDir) -and
    (Test-Path -LiteralPath $BackupVenv)
) {
    Move-Item -LiteralPath $BackupVenv -Destination $VenvDir
}
if (-not (Test-Path -LiteralPath $PythonExecutable)) {
    throw "먼저 scripts\install.ps1을 실행하세요."
}
foreach ($lockFile in @($RuntimeLock, $DevLock)) {
    if (-not (Test-Path -LiteralPath $lockFile)) {
        throw "해시 잠금 파일을 찾을 수 없습니다: $lockFile"
    }
}
if (Test-Path -LiteralPath $BackupVenv) {
    throw "이전 업데이트 백업이 남아 있습니다: $BackupVenv"
}

$BasePython = & $PythonExecutable -c "import sys; print(sys._base_executable)"
if ($LASTEXITCODE -ne 0 -or -not $BasePython) {
    throw "운영 가상환경의 기본 Python을 확인하지 못했습니다."
}
$BasePython = $BasePython.Trim()
$ValidationVenv = Join-Path ([System.IO.Path]::GetTempPath()) (
    "naver-stock-bot-update-" + [guid]::NewGuid().ToString("N")
)
$ValidationPython = Join-Path $ValidationVenv "Scripts\python.exe"

try {
    & $BasePython -m venv $ValidationVenv
    if ($LASTEXITCODE -ne 0) {
        throw "검증용 가상환경을 만들지 못했습니다."
    }
    & $ValidationPython -m pip install --require-hashes --only-binary=:all: -r $DevLock
    if ($LASTEXITCODE -ne 0) {
        throw "검증용 해시 잠금 의존성을 설치하지 못했습니다."
    }
    & $ValidationPython -m pip install --no-deps --no-build-isolation -e $RepoRoot
    if ($LASTEXITCODE -ne 0) {
        throw "검증용 로컬 애플리케이션을 설치하지 못했습니다."
    }
    & $ValidationPython -m pytest $RepoRoot
    if ($LASTEXITCODE -ne 0) {
        throw "검증용 가상환경의 테스트가 실패했습니다."
    }
}
finally {
    if (Test-Path -LiteralPath $ValidationVenv) {
        Remove-Item -LiteralPath $ValidationVenv -Recurse -Force
    }
}

$runningTasks = @()
foreach ($taskName in @("NaverStockBot-Slack", "NaverStockBot-DailyCheck")) {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($task -and $task.State -eq "Running") {
        Stop-ScheduledTask -TaskName $taskName
        $runningTasks += $taskName
    }
}

$swapped = $false
try {
    Move-Item -LiteralPath $VenvDir -Destination $BackupVenv
    $swapped = $true

    & $BasePython -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) {
        throw "새 운영 가상환경을 만들지 못했습니다."
    }
    $NewPython = Join-Path $VenvDir "Scripts\python.exe"
    & $NewPython -m pip install --require-hashes --only-binary=:all: -r $RuntimeLock
    if ($LASTEXITCODE -ne 0) {
        throw "새 운영 환경의 해시 잠금 의존성을 설치하지 못했습니다."
    }
    & $NewPython -m pip install --no-deps --no-build-isolation -e $RepoRoot
    if ($LASTEXITCODE -ne 0) {
        throw "새 운영 환경에 로컬 애플리케이션을 설치하지 못했습니다."
    }
    & $NewPython -m naver_stock_bot --doctor --env-file $EnvFile
    if ($LASTEXITCODE -ne 0) {
        throw "새 운영 환경의 진단에 실패했습니다."
    }

    $swapped = $false
    Remove-Item -LiteralPath $BackupVenv -Recurse -Force
}
catch {
    if ($swapped) {
        if (Test-Path -LiteralPath $VenvDir) {
            Remove-Item -LiteralPath $VenvDir -Recurse -Force
        }
        Move-Item -LiteralPath $BackupVenv -Destination $VenvDir
        $swapped = $false
    }
    throw
}
finally {
    foreach ($taskName in $runningTasks) {
        Start-ScheduledTask -TaskName $taskName
    }
}

Write-Host "프로그램 업데이트, staging 테스트, 운영 환경 교체가 완료되었습니다."
