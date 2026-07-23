# Configuration reference

Keep `.env` in the repository root or another local, non-OneDrive path. Require these keys:

- `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`: Naver Commerce application credentials.
- `SLACK_BOT_TOKEN`: bot token beginning with `xoxb-`.
- `SLACK_APP_TOKEN`: app token beginning with `xapp-` and `connections:write`.
- `SLACK_CHANNEL_ID`: destination channel containing the bot.
- `STOCK_DATA_DIR`: local OneDrive-synchronized `NaverStockBot` directory.
- `INITIAL_ADMIN_IDS`: comma-separated Slack user IDs; require at least one.

Optional keys are `STOCK_TIMEZONE` (default `Asia/Seoul`), `API_RETRY_ATTEMPTS` (default `3`), `API_RETRY_BASE_SECONDS` (default `1.0`), `LOG_LEVEL`, and `NAVER_PROXY_URL`. Set `NAVER_PROXY_URL=socks5://127.0.0.1:8765` only after the documented AWS Lightsail SSH tunnel is working. The setting applies only to the Naver HTTP client; Slack and other traffic remain direct.

Grant the Slack bot only `chat:write` and `commands` unless file exchange is added later. Enable Socket Mode with an app-level token. Give the Naver application only the minimum product access offered by the developer portal. Regardless of portal granularity, this service enforces read-only behavior by calling only OAuth token issuance and `POST /v1/products/search`; never add product update endpoints.

When reporting configuration state, show key names and whether they are set. Redact all values and token fragments.

Use this PowerShell check when concrete evidence is needed. It retains only a Boolean and never prints the value:

```powershell
$requiredKeys = @("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "SLACK_CHANNEL_ID", "STOCK_DATA_DIR", "INITIAL_ADMIN_IDS")
$keyState = @{}
Get-Content -LiteralPath .\.env | ForEach-Object {
    if ($_ -match '^\s*([A-Z0-9_]+)\s*=(.*)$') {
        $keyState[$Matches[1]] = -not [string]::IsNullOrWhiteSpace($Matches[2])
    }
}
$requiredKeys | ForEach-Object {
    $state = if ($keyState[$_]) { "set" } else { "missing" }
    Write-Output ("{0}: {1}" -f $_, $state)
}
```

After changing `.env`, restart `NaverStockBot-Slack` so the long-running process reloads it. Do not copy `.env` when transferring the plugin or repository to another environment; enter credentials locally on that machine.
