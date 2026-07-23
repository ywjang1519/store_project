# AWS Lightsail 고정 IP 설정

이 구성은 봇이나 GPT Work를 AWS로 이전하지 않는다. Windows 노트북에서 실행되는
`NaverCommerceClient`의 요청만 SSH SOCKS 터널을 통해 Lightsail의 고정 IPv4로 전송한다.
OneDrive, Slack, 일반 웹 가격 조사는 기존 인터넷 연결을 계속 사용한다.

```text
Windows NaverCommerceClient
    -> 127.0.0.1:8765 SOCKS5
    -> SSH tunnel
    -> Lightsail static IPv4
    -> api.commerce.naver.com
```

## 작업 범위 요약

AWS 콘솔과 Lightsail 서버에서 할 일:

- 서울 리전에 Ubuntu OS Only Nano 인스턴스를 만든다.
- Static IP를 생성해 인스턴스에 연결한다.
- 인바운드 방화벽은 SSH TCP 22만 유지한다.
- SSH 포워딩이 허용됐는지 확인하고 Static IP가 실제 출구 IP인지 검사한다.
- 월 US$10 예산 알림을 만든다.

네이버 커머스 API센터에서 할 일:

- 애플리케이션 API 그룹은 **상품, N배송**만 선택한다.
- **API 호출 IP**에 Lightsail Static IP를 등록한다.

운영 Windows에서 할 일:

- 서울 리전 PEM 키를 직접 내려받아 OneDrive 밖에 보관한다.
- 최초 SSH 접속 후 터널 예약 작업을 등록한다.
- `.env`에 네이버 Client ID, Client Secret과 `NAVER_PROXY_URL`을 설정한다.
- 프록시 출구 IP와 `--doctor` 결과를 확인한다.

AWS 서버에는 봇 소스, GPT Work, OneDrive 데이터, `.env`, 네이버 Client Secret을 올리지
않는다. 외부에 8765 포트나 별도의 프록시 포트를 열지 않는다.

## 1. Lightsail 인스턴스 생성

1. [Lightsail 콘솔](https://lightsail.aws.amazon.com/)에 로그인한다.
2. 리전을 **Asia Pacific (Seoul), `ap-northeast-2`**로 선택한다.
3. **Linux/Unix**, **OS Only**, Ubuntu LTS를 선택한다.
4. **Public IPv4 포함 Nano 플랜(월 US$5, 0.5GB)**을 선택한다.
5. 인스턴스 이름을 `naver-api-gateway`처럼 지정하고 생성한다.
6. 계정의 **SSH keys** 화면에서 서울 리전 개인 키를 내려받아 다음과 같이
   OneDrive 밖에 보관한다.

   ```powershell
   $KeyPath = "$env:USERPROFILE\.ssh\LightsailDefaultKey-ap-northeast-2.pem"
   icacls $KeyPath /inheritance:r
   icacls $KeyPath /grant:r "$($env:USERNAME):(R)"
   ```

개인 키는 `.env`, 저장소, OneDrive에 복사하지 않는다. AWS는 개인 키를 가진 사용자가
인스턴스에 접속할 수 있으므로 안전한 보관을 요구한다.

공식 참고:

- [Lightsail Linux 인스턴스 생성](https://docs.aws.amazon.com/lightsail/latest/userguide/getting-started-with-amazon-lightsail.html)
- [Lightsail SSH 키 관리](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-ssh-in-amazon-lightsail.html)

## 2. 고정 IPv4 연결

1. Lightsail의 **Networking** 화면에서 **Create static IP**를 선택한다.
2. 서울 리전의 `naver-api-gateway` 인스턴스에 연결한다.
3. 이름을 `naver-api-static-ip`처럼 지정한다.
4. 표시된 IPv4를 복사해 별도로 기록한다.

인스턴스의 기본 공인 IP는 중지·재시작 시 바뀔 수 있다. 네이버에 등록할 주소는 반드시
인스턴스에 연결한 **Static IP**여야 한다.

[AWS Static IP 공식 안내](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-static-ip-addresses-in-amazon-lightsail.html)

## 3. 방화벽 정리

인스턴스의 **Networking > IPv4 Firewall**에서 다음과 같이 설정한다.

- 유지: `SSH`, TCP `22`
- 제거: HTTP `80`, HTTPS `443` 및 사용하지 않는 모든 인바운드 규칙
- 별도 프록시 포트는 열지 않는다.

노트북의 외부 IP가 자주 바뀌지 않으면 SSH 22의 Source를 현재 외부 IP `/32`로 제한하는
것이 가장 안전하다. 유동 IP 때문에 제한할 수 없다면 SSH 키 인증만 사용하고 개인 키를
엄격히 보호한다. Lightsail 기본 Ubuntu 인스턴스의 SSH 포트는 생성 시 모든 IP에 열릴
수 있으므로 반드시 방화벽을 검토한다.

[Lightsail 방화벽 공식 안내](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html)

## 4. 최초 SSH 접속

Windows OpenSSH Client가 설치되어 있는지 확인한다.

```powershell
ssh -V
```

명령을 찾지 못하면 관리자 PowerShell에서 설치한다.

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0
```

Lightsail의 브라우저 SSH로 먼저 접속해 서버 지문을 확인한다.

```bash
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
sudo sshd -T | grep -E 'passwordauthentication|permitrootlogin|allowtcpforwarding'
curl -4 https://checkip.amazonaws.com
```

`allowtcpforwarding yes`여야 한다. `curl` 출력은 Lightsail Static IP와 정확히 같아야
한다. `permitrootlogin without-password` 또는 `permitrootlogin prohibit-password`는
root 비밀번호 로그인이 차단된 정상 상태다. 암호 로그인이나 root 로그인을 새로
활성화하지 않는다.

그다음 Windows PowerShell에서 접속한다.

```powershell
ssh -i $KeyPath ubuntu@<STATIC_IP>
```

처음 연결할 때 표시되는 SHA256 지문이 브라우저 SSH에서 확인한 값과 같을 때만 승인한다.
접속되면 종료한다.

```bash
exit
```

## 5. Windows 터널 예약 작업 등록

저장소 루트에서 다음을 실행한다.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\configure-aws-proxy-tunnel.ps1 `
  -GatewayHost "<STATIC_IP>" `
  -KeyPath "$env:USERPROFILE\.ssh\LightsailDefaultKey-ap-northeast-2.pem"
```

이 명령은 `NaverStockBot-AwsTunnel` 로그온 예약 작업을 만들고 즉시 시작한다. 터널이
끊기면 `start-aws-proxy-tunnel.ps1`이 5초 후 다시 연결한다. 같은 이름의 예약 작업이
있으면 교체 전에 확인한다.

상태를 확인한다.

```powershell
Get-ScheduledTask -TaskName "NaverStockBot-AwsTunnel"
Test-NetConnection 127.0.0.1 -Port 8765
curl.exe --socks5-hostname 127.0.0.1:8765 https://checkip.amazonaws.com
```

마지막 명령의 출력은 Lightsail Static IP와 정확히 같아야 한다.

## 6. 봇 설정

저장소 루트의 `.env`에 다음 값을 추가한다.

```dotenv
NAVER_PROXY_URL=socks5://127.0.0.1:8765
```

`NAVER_PROXY_URL`은 네이버 OAuth와 상품 조회 요청에만 적용된다. Slack, OneDrive,
가격 조사 GPT Work는 이 프록시를 사용하지 않는다.

의존성을 갱신하고 읽기 전용 진단을 실행한다.

```powershell
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m naver_stock_bot --doctor --env-file .\.env
```

장기 실행 중인 봇이 있으면 `.env`를 다시 읽도록 재시작한다.

```powershell
Stop-ScheduledTask -TaskName "NaverStockBot-Slack"
Start-ScheduledTask -TaskName "NaverStockBot-Slack"
```

## 7. 네이버 API 호출 IP 등록

네이버 커머스 API센터에서 애플리케이션의 **API호출 IP**에 Lightsail Static IP를
개별 IPv4 형식으로 등록하고 저장한다. 등록한 뒤 `--doctor`가 상품 목록 조회까지
성공하는지 확인한다.

[네이버 API 호출 IP 입력 안내](https://help.sell.smartstore.naver.com/faq/content.help?faqId=15538)

## 8. 비용 및 운영 주의사항

- Public IPv4 포함 Nano 인스턴스: 월 US$5
- 인스턴스에 연결된 Static IP: 추가 비용 없음
- 인스턴스를 중지해도 삭제 전까지 인스턴스 요금이 계속 발생한다.
- Static IP를 인스턴스에서 분리한 채 1시간 넘게 유지하면 시간당 US$0.005가 부과된다.
- 이 용도에는 Load Balancer, NAT Gateway, 별도 디스크, 도메인이 필요 없다.

AWS Billing에서 월 US$10 예산과 이메일 알림을 설정해 예상 밖 리소스 생성을 감시한다.

- [Lightsail 요금 및 중지 상태 과금](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html)
- [AWS 월 비용 예산 생성](https://docs.aws.amazon.com/cost-management/latest/userguide/budget-templates.html)

## 문제 해결

### `Missing privilege separation directory: /run/sshd`

`sshd -T` 진단에 필요한 런타임 디렉터리를 만든 뒤 설정을 다시 검사한다.

```bash
sudo install -d -o root -g root -m 0755 /run/sshd
sudo sshd -t
sudo sshd -T | grep -E 'passwordauthentication|permitrootlogin|allowtcpforwarding'
```

`allowtcpforwarding` 철자에 `r`이 포함됐는지도 확인한다.

### 로컬 포트 8765가 열리지 않음

```powershell
Get-ScheduledTaskInfo -TaskName "NaverStockBot-AwsTunnel"
powershell -ExecutionPolicy Bypass -File .\scripts\start-aws-proxy-tunnel.ps1 `
  -GatewayHost "<STATIC_IP>" `
  -KeyPath "$env:USERPROFILE\.ssh\LightsailDefaultKey-ap-northeast-2.pem"
```

수동 실행 결과에서 SSH 키 경로, 호스트 지문, 방화벽 22번 포트를 확인한다.

### `GW.IP_NOT_ALLOWED`

`curl.exe --socks5-hostname ... https://checkip.amazonaws.com`의 출력과 네이버에 등록한
IPv4가 같은지 확인한다. 기본 공인 IP가 아니라 Static IP를 등록해야 한다.

### 터널은 정상이지만 봇만 직접 연결함

`.env`의 `NAVER_PROXY_URL` 존재 여부를 값 노출 없이 확인하고 봇 예약 작업을 재시작한다.
`httpx[socks]` 의존성이 설치되지 않았다면 `pip install -r requirements.txt`를 다시
실행한다.
