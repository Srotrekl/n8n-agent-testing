"""Offline tests of the configuration loading."""

from pathlib import Path

import pytest

from tests.config import get_settings, load_env_file


def _env_file(tmp_path: Path, content: str) -> Path:
    path = tmp_path / ".env"
    path.write_text(content, encoding="utf-8")
    return path


def _unset(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    # setenv first so monkeypatch restores the original state after the test
    monkeypatch.setenv(name, "placeholder")
    monkeypatch.delenv(name)


def test_env_file_value_is_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _unset(monkeypatch, "REQUEST_TIMEOUT_S")

    load_env_file(_env_file(tmp_path, "REQUEST_TIMEOUT_S=7\n"))

    assert get_settings().request_timeout_s == 7


def test_shell_variable_wins_over_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REQUEST_TIMEOUT_S", "30")

    load_env_file(_env_file(tmp_path, "REQUEST_TIMEOUT_S=7\n"))

    assert get_settings().request_timeout_s == 30


def test_empty_environment_gives_defaults() -> None:
    settings = get_settings({})

    assert settings.webhook_url == "http://localhost:5678/webhook/poptavka"
    assert settings.request_timeout_s == 120
    assert settings.agent_version == "unknown"
    assert settings.model == "unknown"


def test_evidence_labels_come_from_the_environment() -> None:
    settings = get_settings({"AGENT_VERSION": "v1", "OLLAMA_MODEL": "model-test"})

    assert settings.agent_version == "v1"
    assert settings.model == "model-test"


def test_empty_evidence_labels_are_reported_as_unknown() -> None:
    settings = get_settings({"AGENT_VERSION": "", "OLLAMA_MODEL": ""})

    assert settings.agent_version == "unknown"
    assert settings.model == "unknown"


def test_non_numeric_timeout_is_rejected() -> None:
    with pytest.raises(ValueError):
        get_settings({"REQUEST_TIMEOUT_S": "two minutes"})
