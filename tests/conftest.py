"""Shared pytest setup: load .env once and expose the settings."""

import pytest

from tests.config import Settings, get_settings, load_env_file

load_env_file()


@pytest.fixture(scope="session")
def settings() -> Settings:
    return get_settings()
