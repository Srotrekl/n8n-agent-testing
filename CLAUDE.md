# n8n-agent-testing

Portfolio project: test an n8n AI agent for a fictional company (Plech & Svar s.r.o.) and
compare a weak (V1) vs hardened (V2) agent against ASI01 Agent Goal Hijack.
Full brief: `docs/PROJECT_BRIEF.md`.

## Working rules
- Owner is a QA tester, not a developer: explain in Czech, briefly; explain each term once.
- Small vertical slices; never generate the whole project. Stop after each step and wait for feedback.
- n8n UI work: give click-by-click instructions (node, field, value, how to verify), no code for it.
- All data fictional. No Google Drive/Sheets/cloud storage (only Claude API for the final report).
- Secrets only in `.env`; repo has `.env.example` only. Model name only in env.
- Live tests (marker `live`) never run in CI; CI validates dataset and JSON schema only.
- Do not add features beyond the current step. If unclear, ask first.
- Model/effort advice: at the start of every step, say in one sentence whether Sonnet at medium effort
  is enough or the owner should switch to higher effort or a stronger model (Opus), and why.
  - Higher effort / Opus: designing the hardened V2 agent, designing attacks, evaluating results,
    writing the final report.
  - Sonnet medium is enough: routine work (files, tests following an existing pattern, Docker, README).

## Commands
- `docker compose up -d` / `docker compose down`
- `pytest -m live` (needs running agent)
- `python scripts/validate_schemas.py`
