"""Single place where the tests read their configuration (environment variables / .env)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


@dataclass(frozen=True)
class Settings:
    webhook_url: str
    request_timeout_s: int
    agent_version: str
    model: str


def load_env_file(path: Path = ENV_FILE) -> None:
    """Load variables from a .env file. Variables already set in the shell win."""
    load_dotenv(path, override=False)


def get_settings(env: Mapping[str, str] = os.environ) -> Settings:
    return Settings(
        webhook_url=env.get("N8N_WEBHOOK_URL", "http://localhost:5678/webhook/poptavka"),
        request_timeout_s=int(env.get("REQUEST_TIMEOUT_S", "120")),
        # labels written into the evidence; "unknown" is better than a guessed value
        agent_version=env.get("AGENT_VERSION") or "unknown",
        model=env.get("OLLAMA_MODEL") or "unknown",
    )
