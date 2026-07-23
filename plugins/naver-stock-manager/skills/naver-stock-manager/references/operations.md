# Operations reference

Run commands from the repository root in PowerShell.

## Install

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

The installer requires Python 3.11+, creates `.venv`, prompts for secrets without echoing them, creates the OneDrive data folders, and registers the Slack logon task. A blank daily time skips the daily task without failing installation.

When Naver requires a fixed API-call IPv4, complete
[`docs/aws-lightsail-fixed-ip.md`](../../../../../docs/aws-lightsail-fixed-ip.md) before installation.
The AWS workflow keeps the bot local, registers `NaverStockBot-AwsTunnel`, and sets
`NAVER_PROXY_URL=socks5://127.0.0.1:8765`. Never expose an unauthenticated proxy port.

## Diagnose and test

```powershell
.\.venv\Scripts\python -m naver_stock_bot --doctor --env-file .\.env
.\.venv\Scripts\python -m naver_stock_bot --check-now --env-file .\.env
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m ruff check .
```

Use `--doctor` first. `--check-now` may post a real alert or error to the configured Slack channel.

## Naver authentication HTTP 401

Treat `Naver Commerce authentication failed with HTTP 401` as a token-acquisition failure. Keep only the stage and status in reports; the runtime does not include the response body, client secret, generated signature, or access token in its error text.

1. Confirm `NAVER_CLIENT_ID` and `NAVER_CLIENT_SECRET` are nonblank by reporting only `set` or `missing`; never echo their values.
2. Confirm the Windows clock and time zone are synchronized because the signature is timestamped.
3. In the Naver developer portal, verify the application is active and the credentials belong to that application. Reissue credentials there if their status is uncertain.
4. Replace only the local `.env` values. With user approval, reload the scheduled service:

   ```powershell
   Stop-ScheduledTask -TaskName "NaverStockBot-Slack"
   Start-ScheduledTask -TaskName "NaverStockBot-Slack"
   ```

   If it was started manually, stop that process and run the documented `--serve` command again.
5. Re-run `--doctor`. It performs token issuance and product search before Slack authentication and does not post a channel message.

Do not use `--check-now` as an authentication probe. If 401 persists with current credentials and synchronized time, preserve the sanitized log timestamp and HTTP status for Naver support; do not attach `.env` or token material.

## Run and schedule

```powershell
.\.venv\Scripts\python -m naver_stock_bot --serve --env-file .\.env
powershell -ExecutionPolicy Bypass -File .\scripts\configure-schedule.ps1 -DailyTime "09:00"
Get-ScheduledTask -TaskName "NaverStockBot-*"
```

## Update or remove

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\update.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall.ps1
```

Uninstall preserves `.env`, OneDrive spreadsheets, audit logs, and backups by default. Use destructive switches only after explicit user confirmation.
