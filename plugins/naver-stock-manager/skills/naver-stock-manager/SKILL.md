---
name: naver-stock-manager
description: Install, configure, diagnose, update, and recover the local Naver Commerce inventory monitor and Slack Socket Mode bot. Use when Codex needs to set up this repository, validate Naver or Slack connectivity, inspect OneDrive threshold synchronization, manage Windows scheduled tasks, analyze redacted logs, or repair the naver-stock-bot service without modifying live Naver inventory.
---

# Naver Stock Manager

Operate the repository's read-only inventory service safely. Treat the Python program as the runtime and this skill as its setup and diagnostic guide.

## Locate and inspect

1. Find the repository containing `pyproject.toml` with project name `naver-stock-bot`.
2. Read its `AGENTS.md` before changing files.
3. Inspect `.env` only for key presence. Never print or quote secret values.
4. Read [configuration.md](references/configuration.md) for credentials, Slack permissions, or OneDrive paths.
5. Read [operations.md](references/operations.md) for installation, diagnostics, scheduling, updates, and recovery commands.

## Choose the workflow

- For a new machine, run the interactive `scripts/install.ps1` workflow.
- For a health question, run `--doctor` before proposing changes.
- For an immediate inventory test, run `--check-now` only after configuration passes.
- For schedule changes, use `scripts/configure-schedule.ps1`; do not hand-edit Task Scheduler XML.
- For updates, run tests before `scripts/update.ps1` changes the installed environment.
- For removal, preserve OneDrive data and backups unless the user explicitly requests deletion.

## Diagnose in layers

Check, in order:

1. Python 3.11+ and `.venv` availability.
2. Required configuration keys and local data directory access.
3. Naver token acquisition and read-only product listing.
4. OneDrive workbook parsing, backup, and audit state.
5. Slack token validation, channel membership, and Socket Mode connection.
6. Windows tasks `NaverStockBot-Slack` and `NaverStockBot-DailyCheck`.

Report the first failing layer, sanitized evidence, and a reversible fix. For remote connection failures, use the read-only `--doctor` command as the narrow recheck; do not substitute `--check-now`, which can post a real alert. Then re-run the full doctor flow after remediation.

## Safety boundaries

- Never add Naver write/update endpoints or change live inventory.
- Never store `.env` under OneDrive or commit it to Git.
- Never expose tokens in command output, logs, patches, or responses.
- Do not delete runtime data, backups, configuration, or scheduled tasks without explicit authorization.
- Mock Naver and Slack in tests. Do not use production credentials for verification.
