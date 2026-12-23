"""achievements-config update and check, on temporary files."""

from pathlib import Path

import pytest
from click.testing import CliRunner, Result

from achievements_analyser.config_command import cli
from achievements_analyser.settings import (
    AppConfig,
    LoginConfig,
    PercentageSyncConfig,
    SteamApiConfig,
    SyncConfig,
    WebConfig,
)

COMPLETE = (
    "[login]\nmax_failures = 3\nlock_minutes = 20\nreauth_minutes = 7\n"
    "[steam]\ncalls_per_second = 2.0\ndaily_warning = 1000\n"
    "[sync]\ninterval_hours = 12\ngame_max_age_days = 5\nskip_max_age_days = 20\nunlocks_max_age_days = 25\nhistory_days = 60\n"
    "[percentage_sync]\ninterval_minutes = 30\ndelta_hours = 12\nhistory_days = 3\n"
    "[web]\nstatement_timeout_seconds = 20\nprogress_uncertain_points = 8\n"
)
COMPLETE_SPACED = COMPLETE.replace("\n[", "\n\n[")
WITH_UNKNOWN_FIELD = COMPLETE.replace("reauth_minutes = 7\n", "reauth_minutes = 7\nlock_minute = 20\n")


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "config.toml"


def _run(path: Path, command: str, answers: str = "") -> Result:
    return CliRunner().invoke(cli, [command], obj=path, input=answers)


def test_update_creates_the_file_with_the_recommended_values(path: Path) -> None:
    result = _run(path, "update")

    assert result.exit_code == 0, result.output
    assert AppConfig.load(path) == AppConfig(
        login=LoginConfig(max_failures=5, lock_minutes=15, reauth_minutes=10),
        steam=SteamApiConfig(calls_per_second=1.0, daily_warning=80_000),
        sync=SyncConfig(interval_hours=24, game_max_age_days=7, skip_max_age_days=30, unlocks_max_age_days=30, history_days=90),
        percentage_sync=PercentageSyncConfig(interval_minutes=60, delta_hours=24, history_days=7),
        web=WebConfig(statement_timeout_seconds=15, progress_uncertain_points=5),
    )
    assert "# How long a locked account stays locked\nlock_minutes = 15" in path.read_text(encoding="utf-8")


def test_update_adds_missing_fields_and_keeps_values_and_comments(path: Path) -> None:
    path.write_text("# mine\n[login]\nmax_failures = 3  # keep this\n", encoding="utf-8")

    result = _run(path, "update")

    assert result.exit_code == 0, result.output
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# mine\n[login]\nmax_failures = 3  # keep this\n")
    assert AppConfig.load(path).login == LoginConfig(max_failures=3, lock_minutes=15, reauth_minutes=10)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("", id="new file"),
        pytest.param(COMPLETE_SPACED.partition("\n[web]")[0], id="last section missing"),
        pytest.param(COMPLETE_SPACED.replace("daily_warning = 1000\n", ""), id="field in the middle missing"),
        pytest.param(COMPLETE_SPACED.partition("history_days")[0], id="last field and a section missing"),
    ],
)
def test_update_leaves_one_blank_line_between_sections(path: Path, text: str) -> None:
    if text:
        path.write_text(text, encoding="utf-8")

    result = _run(path, "update")

    assert result.exit_code == 0, result.output
    updated = path.read_text(encoding="utf-8")
    assert "\n\n\n" not in updated
    assert updated.count("\n\n[") == updated.count("\n[")
    assert not updated.endswith("\n\n")


def test_update_leaves_a_complete_file_alone(path: Path) -> None:
    path.write_text(COMPLETE, encoding="utf-8")

    result = _run(path, "update")

    assert result.exit_code == 0, result.output
    assert path.read_text(encoding="utf-8") == COMPLETE


@pytest.mark.parametrize(("answer", "kept"), [("y\n", False), ("n\n", True)])
def test_update_removes_unknown_fields_only_after_asking(path: Path, answer: str, kept: bool) -> None:
    path.write_text(WITH_UNKNOWN_FIELD, encoding="utf-8")

    result = _run(path, "update", answer)

    assert "login.lock_minute is unknown" in result.output
    assert ("lock_minute = 20" in path.read_text(encoding="utf-8")) is kept
    # A kept unknown field still stops the start, so update fails too
    assert result.exit_code == (1 if kept else 0)


def test_update_removes_an_unknown_section(path: Path) -> None:
    path.write_text(COMPLETE + "[logins]\nx = 1\n", encoding="utf-8")

    result = _run(path, "update", "y\n")

    assert result.exit_code == 0, result.output
    assert "logins" not in path.read_text(encoding="utf-8")


def test_update_never_changes_an_invalid_value(path: Path) -> None:
    text = COMPLETE.replace("lock_minutes = 20", "lock_minutes = 0")
    path.write_text(text, encoding="utf-8")

    result = _run(path, "update")

    assert result.exit_code == 1
    assert "$.login.lock_minutes" in result.output
    assert path.read_text(encoding="utf-8") == text


def test_update_rejects_broken_toml_without_writing(path: Path) -> None:
    path.write_text("[login\n", encoding="utf-8")

    result = _run(path, "update")

    assert result.exit_code == 1
    assert "no valid TOML" in result.output
    assert path.read_text(encoding="utf-8") == "[login\n"


def test_check_accepts_a_complete_file(path: Path) -> None:
    path.write_text(COMPLETE, encoding="utf-8")

    result = _run(path, "check")

    assert result.exit_code == 0, result.output


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (COMPLETE.replace("lock_minutes = 20\n", ""), "Missing: login.lock_minutes"),
        (WITH_UNKNOWN_FIELD, "Unknown: login.lock_minute"),
        (COMPLETE.replace("lock_minutes = 20", "lock_minutes = -1"), "$.login.lock_minutes"),
        ("login = 5\n", "login is not a section"),
    ],
)
def test_check_reports_problems_and_changes_nothing(path: Path, text: str, message: str) -> None:
    path.write_text(text, encoding="utf-8")

    result = _run(path, "check")

    assert result.exit_code == 1
    assert message in result.output
    assert path.read_text(encoding="utf-8") == text


def test_check_names_update_for_a_missing_file(path: Path) -> None:
    result = _run(path, "check")

    assert result.exit_code == 1
    assert "achievements-config update" in result.output
    assert not path.exists()
