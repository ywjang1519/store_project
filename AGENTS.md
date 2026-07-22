# Repository Guidelines

## Project Structure & Module Organization

This repository contains a Windows-hosted Python service that reads Naver Commerce inventory, synchronizes administrator-defined thresholds from OneDrive, and sends Slack alerts through Socket Mode. Keep application code under `src/naver_stock_bot/`, with integrations separated into `naver/`, `slack/`, and `storage/`. Place tests in `tests/` with the same module layout. PowerShell automation belongs in `scripts/`; the Codex helper plugin belongs in `plugins/naver-stock-manager/`, with its catalog at `.agents/plugins/marketplace.json`. Keep OneDrive spreadsheets, logs, and backups outside the repository. Keep `.env` in the repository root but untracked.

## Build, Test, and Development Commands

Keep these commands stable:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m ruff format --check .
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

Use a dedicated `--check-now` CLI option for a safe manual inventory run. Installation scripts must be idempotent and must not replace existing configuration without confirmation.

## Coding Style & Naming Conventions

Use Python 3.11+, four-space indentation, and type hints. Follow `snake_case` for modules, functions, and variables; `PascalCase` for classes; and `UPPER_SNAKE_CASE` for constants. Format and lint with Ruff. Keep API transport, business rules, Slack handlers, and file persistence independent. Do not perform network or filesystem work directly inside parsing functions.

## Testing Guidelines

Use pytest. Name files `test_<module>.py` and tests `test_<behavior>`. Mock Naver and Slack endpoints; automated tests must never use production tokens or modify live inventory. Cover threshold comparisons, pagination, retries, Excel/Slack conflict resolution, authorization, and malformed files. Add a regression test for every bug fix.

## Commit & Pull Request Guidelines

No Git history exists yet, so use Conventional Commits such as `feat: add inventory pagination` or `fix: preserve newer Slack threshold`. Pull requests should describe behavior changes, tests run, configuration or permission changes, and rollback steps. Link relevant issues and include Slack screenshots when message layouts change.

## Multi-Agent Development

Use multiple agents for independent modules such as Naver, Slack, storage, and tests. Define ownership and interfaces before parallel edits; avoid overlapping files. The primary agent integrates changes, reviews the combined diff, and runs all tests. Agents must report changed files and verification.

## Security & Configuration

Commit `.env.example`, never `.env`. Exclude credentials from Git, OneDrive, logs, fixtures, and screenshots. Request read-only Naver permissions, validate Slack administrator IDs, redact tokens in errors, and preserve audit logs for configuration changes.
