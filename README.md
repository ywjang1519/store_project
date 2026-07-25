# Naver Stock Bot

네이버 커머스 API에서 상품 단위 재고를 읽고, OneDrive의 관리자 기준치와 비교해 Slack에 부족 재고를 알리는 Windows용 Python 서비스입니다. 네이버 상품과 재고는 절대 수정하지 않습니다.

## 주요 기능

- 하루 한 번 기준치 이하 상품을 Slack 한 메시지로 알림
- Slack Socket Mode의 `/stock` 명령으로 조회·점검·기준치·관리자 관리
- OneDrive `thresholds.xlsx` 직접 편집과 Slack 변경의 최근 값 우선 동기화
- API 일시 오류 재시도, 감사 로그, 자동 백업
- 대화형 설치·업데이트·제거 PowerShell 스크립트
- 설치와 장애 진단을 돕는 로컬 Codex 플러그인

## 빠른 시작

1. Python 3.11 이상과 Slack 앱을 준비합니다.
2. 네이버 커머스 API 애플리케이션을 발급합니다.
3. 고정 API 호출 IP가 필요하면 [AWS Lightsail 고정 IP 설정](docs/aws-lightsail-fixed-ip.md)을
   먼저 완료합니다. 봇과 GPT Work는 Windows 노트북에 그대로 유지됩니다.
4. PowerShell에서 다음을 실행합니다.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

설치 스크립트는 `requirements.lock`의 해시가 일치하는 wheel만 설치하며, 로컬
애플리케이션 빌드는 격리 다운로드 없이 수행합니다.
개발 환경의 기존 설치 명령인
`.\.venv\Scripts\python -m pip install -r requirements-dev.txt`도
`requirements-dev.lock`을 통해 같은 해시 검증을 적용합니다.

설치 후 수동 점검:

```powershell
.\.venv\Scripts\python -m naver_stock_bot --check-now --env-file .\.env
```

봇 실행:

```powershell
.\.venv\Scripts\python -m naver_stock_bot --serve --env-file .\.env
```

상품 목록을 Excel로 내보내 기준치를 일괄 입력한 뒤 가져올 수 있습니다.

```powershell
.\.venv\Scripts\python -m naver_stock_bot --export-template --env-file .\.env
.\.venv\Scripts\python -m naver_stock_bot --import-template "C:\path\product-template.xlsx" --env-file .\.env
```

실행 시각이 확정되면 예약 작업을 등록하거나 갱신합니다.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\configure-schedule.ps1 -DailyTime "09:00"
```

프로그램을 업데이트할 때는 다음 스크립트를 실행합니다.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\update.ps1
```

업데이트 스크립트는 임시 staging 가상환경에 `requirements-dev.lock`을 설치해 전체
테스트를 먼저 통과시킵니다. 이후에만 예약 작업을 멈추고 `requirements.lock`으로 새
운영 가상환경을 만든 뒤 진단합니다. 실패하면 기존 `.venv`를 복원하고 실행 중이던
예약 작업을 다시 시작합니다.

## Slack 앱 권한

Socket Mode를 활성화하고 앱 수준 토큰에 `connections:write`를 부여합니다. Bot Token에는 `chat:write`와 `commands`가 필요합니다. `/stock` Slash Command를 만든 뒤 봇을 알림 채널에 초대하세요.

## 보안

`.env`는 프로젝트 로컬에만 두고 Git과 OneDrive에 동기화하지 마세요. 로그·오류 메시지·테스트에 실제 토큰을 넣지 않습니다. 네이버 API 사용 범위는 상품 조회로 제한합니다.

AWS 고정 IP 구성은 SSH SOCKS 터널을 사용하며 공개 프록시 포트를 만들지 않습니다.
`NAVER_PROXY_URL`은 네이버 커머스 요청에만 적용되고 Slack, OneDrive, 일반 웹 가격
조사에는 영향을 주지 않습니다.

## 다른 환경에 Codex 플러그인 설치

이 PC에는 플러그인을 등록하지 않습니다. 다른 환경으로 저장소 전체를 복사한 다음, 그 환경의 저장소 루트에서 실행하세요.

```powershell
codex plugin marketplace add "C:\path\to\store_project"
codex plugin add naver-stock-manager@personal
codex plugin list
```

설치 후 Codex에서 `$naver-stock-manager`를 호출하면 설치, 진단, 예약 작업 및 복구 절차를 안내합니다. Python 서비스는 플러그인과 별도로 계속 실행됩니다.
