# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Quality gate `python scripts/check.py` (pre-commit hooks and offline tests).
- Ruff linting and formatting, including security rules.
- Secret scanning with gitleaks (staged changes and git history).
- Offline unit tests for configuration loading and the quality gate.
- `.editorconfig`, `.gitattributes`, `pyproject.toml`.
- `SECURITY.md`, Dependabot configuration and a review checklist.
- Checker that blocks n8n workflow exports with secrets or non-fictional e-mails. It covers
  secret field names, name/value pairs (headers, query parameters, Set fields) and literal
  secrets inside JSON, code and URL strings; n8n expressions and reserved fictional domains
  are accepted.
- Docker healthchecks.

### Changed
- Pytest configuration moved from `pytest.ini` to `pyproject.toml`; unknown markers now fail.
- Project brief moved to `.claude/PROJECT_BRIEF.md`.

### Security
- n8n and Ollama are reachable from this machine only (`127.0.0.1`).
- Workflows cannot read container environment variables; version notifications are off.

### Fixed
- Tests now load `.env`; before, changing it had no effect.
