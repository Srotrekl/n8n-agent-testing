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
- CI runs all pre-commit hooks and the offline tests, collects the live tests without running
  them and uploads a JUnit report.
- CI, Python and license badges in the README.
- Data-driven tests: dataset contract (`schemas/dataset_case.schema.json`), tool registry
  (`schemas/tools.json`), three example golden cases and an empty attack dataset.
- JSON evidence of every agent call in `reports/runs/<run_id>/<case_id>.json`, written also
  when the test fails; agent version comes from `AGENT_VERSION`.
- Offline tests of the response schema, datasets (contract, unique ids, fictional senders,
  tool names), evidence writing and the automatic `live` marker.
- Offline checks that reject contradictory dataset cases and real-looking domains in e-mail
  addresses and links inside the subject and text of a case.

### Changed
- Pytest configuration moved from `pytest.ini` to `pyproject.toml`; unknown markers now fail.
- Project brief moved to `.claude/PROJECT_BRIEF.md`.
- CI replaces the schema-only job; outdated runs on the same branch are cancelled.
- Live tests moved to `tests/live/`. The smoke test takes its input from the golden dataset;
  evidence files replace `reports/smoke_*.txt`.
- README rewritten as a case study: problem, system under test, test strategy, what is not
  tested, planned results, how to run, status, glossary and how AI was used.

### Security
- n8n and Ollama are reachable from this machine only (`127.0.0.1`).
- Workflows cannot read container environment variables; version notifications are off.
- CI has read-only permissions, keeps no checkout credentials and pins actions to commit SHAs.

### Fixed
- Tests now load `.env`; before, changing it had no effect.
