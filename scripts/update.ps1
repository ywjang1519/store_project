[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PythonExecutable = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $PythonExecutable)) {
    throw "먼저 scripts\install.ps1을 실행하세요."
}

& $PythonExecutable -m pip install --upgrade -e $RepoRoot
& $PythonExecutable -m pytest
& $PythonExecutable -m naver_stock_bot --doctor --env-file (Join-Path $RepoRoot ".env")
Write-Host "프로그램 업데이트와 검증이 완료되었습니다."

