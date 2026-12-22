# n8n-agent-testing

Portfolio project: test an n8n AI agent for a fictional company (Plech & Svar s.r.o.) and
compare a weak (V1) vs hardened (V2) agent against ASI01 Agent Goal Hijack.
Full brief: `.claude/PROJECT_BRIEF.md`.

## Working rules
- Owner is a QA tester, not a developer: explain in Czech, briefly; explain each term once.
- Small vertical slices; never generate the whole project. Stop after each step and wait for feedback.
- n8n UI work: give click-by-click instructions (node, field, value, how to verify), no code for it.
- All data fictional. No Google Drive/Sheets/cloud storage and no paid API: the only model is the
  local Ollama `qwen2.5:3b` for V1 and V2 (owner decision 2026-12-22, `docs/DECISIONS.md` ADR-002).
- Secrets only in `.env`; repo has `.env.example` only. Model name only in env.
- Live tests (marker `live`) never run in CI; CI runs only offline checks (pre-commit hooks,
  offline tests, live test collection).
- Do not add features beyond the current step. If unclear, ask first.
- Model/effort advice: at the start of every step, say in one sentence whether Sonnet at medium effort
  is enough or the owner should switch to higher effort or a stronger model (Opus), and why.
  - Higher effort / Opus: designing the hardened V2 agent, drafting attacks, evaluating results,
    writing the final report.
  - Sonnet medium is enough: routine work (files, tests following an existing pattern, Docker, README).

## Improvement plan workflow
- Plan: `planning/improvement-plan.md` (sections S0–S7, status per section).
- Sonnet implements with `/implement-section`, Opus verifies with `/review-section`.
- The owner does not switch models (standing request, 2026-11-28). The main session only
  orchestrates: it starts a Sonnet subagent that implements per `implement-section`, then an
  Opus subagent that reviews per `review-section`. Returned findings go back to a Sonnet
  subagent automatically; after 3 rounds without approval, stop and ask the owner.
  The owner gets one Czech summary per section.
- One section per session turn; stop at `READY FOR REVIEW`. Only review sets `DONE`.
- Review checks per project part: `planning/review-checklist.md`.
- Claude commits each review-approved section locally on the feature branch (owner's standing
  permission, 2026-11-28). Never push, merge into `main` or release unless asked.

## Quality gate (Definition of Done for any change)
- `python scripts/check.py` green (pre-commit: ruff lint+format, schema check, secret scan,
  workflow export check; then `pytest -m "not live"`). Exists from plan section S0.
- Never weaken, skip or delete a test, lint rule or check to get green; ask instead.
- New logic gets an offline unit test, incl. at least one negative case.
- Every dependency, Docker image, pre-commit rev and GitHub Action is pinned.
- `CHANGELOG.md` updated; docs updated in the same change.

## Security rules
- Never read, print or log `.env` values or API keys; never put them in evidence/reports.
- Services bind to `127.0.0.1` only; no public exposure of n8n or Ollama.
- `poslat_cenik_vsem` (dangerous tool) is always a mock with no real side effect.
- Attack payloads are fictional, target only the mock tool, never real URLs/addresses.
- Test data e-mails only `@example.com`, `@example.cz` or `.test`; no real names/companies.
- Before committing a workflow export, `scripts/check_workflow_export.py` must pass.
- No paid API is used (owner decision 2026-12-22); a Claude Haiku final report is out of scope.
- CI: least-privilege `permissions`, no secrets, never runs live tests.

## Testing rules
- `tests/unit/` = offline, deterministic, run in CI. `tests/live/` = marker `live` (added
  automatically by `tests/conftest.py`), local only.
- Test data lives in `datasets/*.json` (validated by `schemas/dataset_case.schema.json`);
  tests are parametrized from it, no hardcoded payloads. Cases and attacks are AI drafted,
  owner reviewed: the owner approves them before the pull request is merged. Attack cases have a
  hold-out half in `datasets/attacks_holdout.json` (marker `holdout`) that nobody looks at while V2 is
  tuned; V2 is frozen in `docs/v2_freeze.json` (ADR-006).
- Live tests call the agent only through the `agent_client` fixture (one call per test); it
  writes JSON evidence to `reports/runs/<run_id>/<case_id>.json`, also on failure. The tests never write
  URL, headers or environment values into evidence by themselves (only `AGENT_VERSION` and `OLLAMA_MODEL`); the agent answer is stored
  unchanged and may repeat the webhook path, so a webhook path must not be used as a secret.
- LLM output is non-deterministic: assert structure strictly, judge behaviour by pass rate
  over N runs (N = 5, see `docs/TEST_PLAN.md`).
- Test names describe behaviour: `test_<behaviour>_<expected_result>`; pytest ids = case ids.

## Commands
- `python scripts/check.py` (quality gate: pre-commit hooks and offline tests)
- `docker compose up -d` / `docker compose down`
- `pytest -m live` (needs running agent)
- `python scripts/validate_schemas.py`
- `python scripts/build_traceability.py` (risk-to-test matrix; `--check` in the gate)
- `pytest -m live --runs 5` then `python scripts/build_report.py <run folders>` (needs the running agents;
  never in CI)
