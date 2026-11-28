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

### Changed
- Pytest configuration moved from `pytest.ini` to `pyproject.toml`; unknown markers now fail.
- Project brief moved to `.claude/PROJECT_BRIEF.md`.

### Fixed
- Tests now load `.env`; before, changing it had no effect.
