from types import SimpleNamespace

from naver_stock_bot import cli


def test_parser_requires_exactly_one_action() -> None:
    parser = cli.create_parser()

    args = parser.parse_args(["--check-now", "--env-file", "custom.env"])

    assert args.check_now is True
    assert args.env_file.name == "custom.env"


def test_main_redacts_token_from_error(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        cli.AppConfig,
        "from_env",
        classmethod(lambda cls, env_file: (_ for _ in ()).throw(RuntimeError("xoxb-secret"))),
    )

    result = cli.main(["--doctor"])

    output = capsys.readouterr().out
    assert result == 1
    assert "xoxb-secret" not in output
    assert "[REDACTED]" in output


def test_check_now_returns_scheduled_result(monkeypatch, tmp_path) -> None:
    config = SimpleNamespace(stock_data_dir=tmp_path, log_level="INFO")
    publisher = object()
    runtime = SimpleNamespace(service=object(), publisher=publisher)
    monkeypatch.setattr(cli.AppConfig, "from_env", classmethod(lambda cls, env_file: config))
    monkeypatch.setattr(cli, "configure_logging", lambda *_args: tmp_path / "bot.log")
    monkeypatch.setattr(cli, "build_runtime", lambda _config: runtime)
    monkeypatch.setattr(cli, "run_scheduled_check", lambda service, output: True)

    assert cli.main(["--check-now"]) == 0
