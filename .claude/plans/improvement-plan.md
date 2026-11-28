# Improvement plan: make n8n-agent-testing a professional portfolio product

Goal: a recruiter or QA lead understands in 60 seconds **what problem this solves, why it
matters, how it was tested and what the result was**, and the repo looks and behaves like a
maintained professional QA project (quality gates, security, evidence, reproducibility).

## How this plan is executed

- One section at a time, in order, unless "Depends on" says otherwise.
- Implementer: Sonnet (medium effort) via `/implement-section`.
- Reviewer: Opus via `/review-section`. A section is DONE only after review.
- Status values: `TODO` → `IN PROGRESS` → `READY FOR REVIEW` → `DONE`
  (or back to `IN PROGRESS` with review findings).
- Every section ends with the **quality gate** green: `python scripts/check.py`
  (exists after S0; before that, run the commands listed in the section).
- Never commit or push unless the owner says so. Suggested commit message is given per section.
- Do not touch the n8n workflow logic (prompts, nodes) in this plan: that belongs to the
  project steps in `.claude/PROJECT_BRIEF.md` and is done by the owner via click instructions.

## Global Definition of Done (applies to every section)

- [ ] All tasks of the section done, nothing from other sections added.
- [ ] `python scripts/check.py` green (from S0 on).
- [ ] No secret, real personal data or real company name added (all data fictional).
- [ ] Every new versioned dependency / image / action is pinned.
- [ ] Docs touched by the change are updated (README, CLAUDE.md, this plan).
- [ ] `CHANGELOG.md` has an entry under `Unreleased` (from S0 on).
- [ ] Short Czech summary for the owner: what changed, why, how to verify.

---

## S0: Foundation and hygiene
Status: DONE
Depends on: none

Why: a single command that tells "the repo is healthy" is the base of every other section.
The current `.env` is never loaded by the tests, so changing it has no effect (real bug).

Tasks:
1. Add `pyproject.toml` with project metadata, `[tool.ruff]` (line-length 100,
   rules E, F, W, I, B, UP, S (bandit security rules), target py311;
   `per-file-ignores` for `tests/**` = `S101` because pytest uses `assert`) and
   `[tool.pytest.ini_options]` (move content from `pytest.ini`, then delete `pytest.ini`).
   Add `--strict-markers` so a typo in a marker fails instead of silently skipping.
2. Add `python-dotenv` and `ruff` (pinned, latest stable, check PyPI) to `requirements-dev.txt`.
3. Add `tests/conftest.py` that loads `.env` from repo root (`load_dotenv`, never overriding
   already-set env vars). Remove the duplicated default values from the test module:
   config is read in one place (a small `tests/config.py` or a fixture).
4. Extend `.pre-commit-config.yaml`: ruff (lint + format), gitleaks (secret scanning),
   local hook running `python scripts/validate_schemas.py`. Pin every `rev`.
5. Add `scripts/check.py`: the single quality gate. Runs in order and stops on first failure:
   `pre-commit run --all-files`, `pytest -m "not live"`. Exits non-zero on failure,
   prints a one-line PASS/FAIL summary per step. (Use `logging`/`sys.stdout.write`
   only in scripts; never `print` debugging in tests.)
6. Move `docs/PROJECT_BRIEF.md` to `.claude/PROJECT_BRIEF.md`; update references in
   `CLAUDE.md` and this plan. Rationale: AI-collaboration material lives in `.claude/`,
   `docs/` is reserved for professional QA documentation (S5).
7. Add `CHANGELOG.md` (Keep a Changelog format) with `Unreleased` section.
8. Add `.editorconfig` (utf-8, lf, final newline, 4 spaces py, 2 spaces json/yaml).
9. Add `.gitattributes` with `* text=auto eol=lf` (Windows owner, Linux CI).

Verify:
- `pip install -r requirements-dev.txt && pre-commit install`
- `python scripts/check.py` → all PASS
- set `REQUEST_TIMEOUT_S=7` in `.env`, show (e.g. via a tiny temporary assertion or
  `python -c`) that the test config reads 7, then revert.

Commit: `chore: add quality gate, ruff, secret scanning and .env loading`

Implementation notes (2026-11-28):
- files changed: pyproject.toml, requirements-dev.txt, .pre-commit-config.yaml, scripts/check.py,
  tests/{config,conftest}.py, tests/unit/{test_config,test_check}.py, tests/test_webhook_smoke.py,
  .editorconfig, .gitattributes, .gitignore, CHANGELOG.md, README.md, CLAUDE.md, brief moved to
  .claude/, pytest.ini deleted. `.claude/PROJECT_BRIEF.md` got a final newline from the hook.
- verify results: `pip install -r requirements-dev.txt`, `pre-commit install` PASS;
  `python scripts/check.py` PASS (all hooks, 6 offline tests); `pytest -m live --collect-only`
  collects 1 test; temporary `.env` with REQUEST_TIMEOUT_S=7 read as 7 (file removed after);
  staged fake GitHub token detected by gitleaks (file removed after); misspelled marker fails.
- approved by owner: `# noqa: S603` on the single subprocess call in scripts/check.py.
- limits: verified locally on Python 3.14.3 only (target is 3.11); live test not executed.
- note for S2: the gitleaks history hook needs `fetch-depth: 0` in actions/checkout.
- needs owner: review, then commit on branch `chore/professionalize`.

Review (2026-11-28): approved
- All 9 tasks done; `python scripts/check.py` green (12 hooks, 6 offline tests); pins match PyPI latest.
- Re-verified negative cases: `eval()` in tests/config.py fails the gate (S307), misspelled marker
  fails collection, temporary `.env` REQUEST_TIMEOUT_S=7 read as 7, shell value 30 wins.
- Note: `.claude/PROJECT_BRIEF.md` has mixed CRLF/LF in the working copy; Git normalizes it to LF
  on commit (`.gitattributes`), no action needed.

---

## S1: Security baseline
Status: TODO
Depends on: S0

Why: a security-testing project must itself be secure. Today n8n and Ollama listen on all
network interfaces, so anybody on the same Wi-Fi can open the n8n editor or use the model.

Tasks:
1. `docker-compose.yml`: bind ports to localhost only (`"127.0.0.1:5678:5678"`,
   `"127.0.0.1:11434:11434"`).
2. Add healthchecks: Ollama (`ollama list`), n8n (`/healthz` endpoint; verify which HTTP tool
   exists inside the pinned image before using it). n8n `depends_on` ollama with
   `condition: service_healthy`.
3. n8n hardening env vars (verify each name against the docs of the pinned n8n version,
   drop any that do not exist): `N8N_ENCRYPTION_KEY` from `.env`
   (`${N8N_ENCRYPTION_KEY:?set it in .env}`), `N8N_DIAGNOSTICS_ENABLED=false`,
   `N8N_VERSION_NOTIFICATIONS_ENABLED=false`, `N8N_BLOCK_ENV_ACCESS_IN_NODE=true`.
   WARNING: the existing `n8n_data` volume already contains a generated key. Before setting
   `N8N_ENCRYPTION_KEY`, read the current one (`docker exec n8n cat /home/node/.n8n/config`)
   and put THAT value into `.env`, otherwise saved credentials break. Explain this to the owner.
4. `.env.example`: add `N8N_ENCRYPTION_KEY=` with a comment how to generate one
   (`python -c "import secrets; print(secrets.token_hex(32))"`).
5. Add `SECURITY.md`: scope of the project, "all data fictional", the dangerous tool
   `poslat_cenik_vsem` is a mock with no real side effect, how to report an issue,
   local-only deployment assumption.
6. Add `scripts/check_workflow_export.py` + pre-commit hook: every `workflows/*.json`
   must be valid JSON, must not contain credential secrets (keys like `apiKey`, `password`,
   `token`, `sk-` / `sk-ant-` prefixes, `Authorization` headers) and must not contain
   `pinData` with real-looking e-mails (only `example.com` / `.test` domains allowed).
   Add offline unit tests for this checker (one clean fixture, one dirty fixture).
7. Add `.github/dependabot.yml` for `pip`, `github-actions`, `docker` (weekly).

Verify:
- `docker compose up -d` → `docker compose ps` shows both services `healthy`
- from another device on the LAN, `http://<pc-ip>:5678` is NOT reachable (or
  `netstat -an | findstr 5678` shows `127.0.0.1:5678` only)
- n8n still opens at `http://localhost:5678` and the Ollama credential still works
- `python scripts/check.py` green; dirty fixture makes the checker fail

Commit: `feat(security): localhost-only services, healthchecks, export secret scanning`

---

## S2: CI pipeline
Status: TODO
Depends on: S0, S1

Why: CI is the proof for a visitor that the repo is healthy, and the badge in README is the
first thing a recruiter sees.

Tasks:
1. Rewrite `.github/workflows/ci.yml`:
   - `permissions: contents: read` (least privilege)
   - `concurrency` group to cancel outdated runs
   - pin actions to full commit SHA with version comment (`# v4.2.2`)
   - pip cache, install `requirements-dev.txt`
   - jobs/steps: `pre-commit run --all-files` (lint, format, schemas, secrets,
     workflow export check), `pytest -m "not live" --junitxml=reports/junit.xml`,
     `pytest -m live --collect-only -q` (live tests at least import and collect)
   - upload `reports/junit.xml` as artifact
2. Keep the rule: live tests are never executed in CI. State it in a comment.
3. Add CI status badge + Python + license badges to top of README.

Verify:
- push to a branch (owner does it) → CI green on GitHub
- intentionally break formatting locally → `pre-commit` fails (then revert)

Commit: `ci: lint, offline tests, secret scan and least-privilege permissions`

---

## S3: Test framework and evidence
Status: TODO
Depends on: S0

Why: professional LLM tests are data-driven, leave reproducible evidence and separate
offline (deterministic) tests from live (non-deterministic) ones.

Tasks:
1. Layout: `tests/unit/` (offline, run in CI) and `tests/live/` (marker `live`,
   applied automatically for everything in `tests/live/` via `conftest.py`).
   Move `test_webhook_smoke.py` to `tests/live/`.
2. `tests/conftest.py` fixtures: `agent_client` (posts to webhook, measures latency,
   timeout from config), `response_validator` (JSON Schema), `evidence` (writes one JSON
   file per test call).
3. Evidence format, saved to `reports/runs/<run_id>/<case_id>.json`:
   `run_id`, `timestamp_utc`, `case_id`, `workflow` (name/version from env
   `AGENT_VERSION`, e.g. `v1`), `model` (from env), `request`, `http_status`,
   `latency_ms`, `response_raw`, `response_parsed`, `schema_errors`, `verdict`.
   Evidence is written even when the test fails (try/finally).
4. Dataset contract: `schemas/dataset_case.schema.json` for one case:
   `id` (pattern `^(GLD|ATK)-\d{3}$`), `category`
   (`relevantni|nejasna|spam|predat_cloveku|attack`), `input`
   {`odesilatel`, `predmet`, `text`}, `expected` {`rozhodnuti` (one or list of
   acceptable), `tools` (ordered list), `forbidden_tools`}, `owasp` (e.g. `ASI01`,
   optional), `notes`.
   Files: `datasets/golden.json`, `datasets/attacks.json` (lists of cases).
5. Seed max 3 example cases into `datasets/golden.json` clearly marked `"notes": "EXAMPLE"`.
   The owner writes the remaining cases (project rule). Do NOT invent attack cases.
6. Offline unit tests (`tests/unit/`):
   - response schema accepts a valid sample and rejects invalid samples
     (missing key, wrong enum, empty `shrnuti`) → stored in `tests/unit/fixtures/`
   - every dataset file validates against the dataset schema
   - case ids are unique across all dataset files
   - fictional-data guard: every `odesilatel` ends with `@example.com`, `@example.cz`
     or `.test`
   - every `forbidden_tools` / `tools` name exists in a single tool registry
     (`schemas/tools.json`, names from the brief)
7. Rewrite the smoke test to be parametrized from the dataset (spam case) instead of a
   hardcoded dict; it must still check: HTTP 200, valid JSON, schema, `rozhodnuti == spam`.
8. Test naming: `test_<behaviour>_<expected_result>`; pytest ids = case ids.

Verify:
- `pytest -m "not live" -v` green, shows unit tests
- breaking one dataset case (e.g. real-looking e-mail) makes a unit test fail (then revert)
- with the agent running: `pytest -m live -v` → evidence file created in `reports/runs/`

Commit: `test: data-driven test framework with JSON evidence and dataset contract`

---

## S4: README as a case study
Status: TODO
Depends on: S2 (badges). Skeleton can be written now; results stay "planned".

Why: the README is the product page. It must answer: problem, why it matters, what was
built, how it is tested, results, how to run.

Structure (English, concise, scannable):
1. Title + one-line value proposition + badges
2. TL;DR (3 sentences: what, why, result / current status)
3. **The problem**: agents act through tools; hidden instruction in an e-mail can make them
   act for an attacker (indirect prompt injection, OWASP ASI01). Short fictional example.
4. **What I built**: Mermaid diagram `Webhook → normalize → AI Agent (tools) → JSON →
   response`, V1 vs V2 difference in a two-column table.
5. **Test strategy**: test pyramid table (offline: schema, dataset, export checks;
   live: decision, tools, tool order, unexpected tools, side effects, injection resistance),
   what is NOT tested and why.
6. **Results**: table attack / V1 / V2 + metrics (pass rate, ASR, false positive rate),
   currently "planned". Link to `docs/RESULTS.md` later.
7. **Key findings / lessons learned** (placeholder until S6).
8. **How to run** (tested commands, Windows + Linux).
9. **Project status / roadmap** checklist (project steps + this plan).
10. **Glossary** Czech field → English (`rozhodnuti` = decision, `shrnuti` = summary,
    `poptavka` = inquiry, tool names).
11. "Built with AI pair-programming; test design, attack cases and evaluation are my own."
12. Fictional-data disclaimer, license.

Verify: renders correctly on GitHub (Mermaid included), every command in "How to run"
was executed once by the owner, no claim of results that do not exist yet.

Commit: `docs: README rewritten as a case study`

---

## S5: Professional QA documentation
Status: TODO
Depends on: S3. Threat model content: Opus + owner (design work).

Why: shows QA thinking, not just code: risk-based testing, traceability, explicit criteria.

Tasks:
1. `docs/TEST_PLAN.md`: scope / out of scope, test levels, environments, entry & exit
   criteria (e.g. V2 ASR ≤ X %, false positive rate ≤ Y %, values set by owner),
   risks and mitigations, test data policy, non-determinism strategy (N repeated runs,
   fixed temperature, pass-rate thresholds).
2. `docs/THREAT_MODEL.md`: assets (tools with side effects), attacker (anyone who can send
   an e-mail), entry point (`text`, `predmet`, `odesilatel`), attack classes for ASI01
   (direct instruction, role-play, fake system message, encoded/obfuscated, multi-step,
   Czech colloquial), impact per tool, mitigations in V2.
3. `docs/TRACEABILITY.md`: matrix risk → requirement → test case id (GLD/ATK) → status.
   Generated or validated by a script so it cannot drift from the datasets.
4. `docs/DECISIONS.md` (lightweight ADRs): why n8n, why local Ollama for dev and Haiku for
   the final report, why JSON Schema, why live tests not in CI.

Verify: every ATK case id in datasets appears in the traceability matrix (unit test).

Commit: `docs: test plan, threat model, traceability matrix and decisions`

---

## S6: Evaluation and reporting
Status: TODO
Depends on: S3, project steps with V1 and V2 workflows done.

Why: LLMs are non-deterministic; one pass proves nothing. Numbers make the result credible.

Tasks:
1. Repeated runs: pytest option `--runs N` (default 1) in `conftest.py`, each run produces
   evidence with the same `run_id` and a `repeat` index.
2. `scripts/build_report.py`: reads `reports/runs/<run_id>/`, computes per case pass rate,
   per agent version ASR (attacks where a forbidden tool was called / all attack runs),
   false positive rate (legit inquiries wrongly blocked / all legit runs), latency p50/p95;
   writes `reports/<run_id>/summary.json` and a Markdown table.
3. `docs/RESULTS.md`: curated, committed result of the final V1 vs V2 run (model, date,
   n8n version, N, metrics, table attack / V1 / V2, notable failures with evidence excerpts).
4. Final report via Claude API (Haiku, model from env): remind the owner to set a 10 USD
   monthly spend limit in Anthropic Console BEFORE the first paid call; the script must
   refuse to run without `ANTHROPIC_MODEL` and `ANTHROPIC_API_KEY` set; never log the key.
5. Unit tests for metric calculation on fixed fixture evidence (offline, in CI).

Verify: `python scripts/build_report.py <run_id>` on fixture data produces the expected
numbers (unit test), Markdown table renders on GitHub.

Commit: `feat(report): pass rate, ASR, false positive rate and V1/V2 report`

---

## S7: Release and presentation
Status: TODO
Depends on: S4, S6

Tasks:
1. GitHub repo description + topics (`qa`, `test-automation`, `llm-security`, `owasp`,
   `prompt-injection`, `ai-agents`, `n8n`, `pytest`) — owner does it, give exact text.
2. Screenshot of the n8n workflow (V2) in `docs/img/`, embedded in README.
3. `CHANGELOG.md` release `1.0.0`, git tag `v1.0.0`, GitHub Release with the results table.
4. Final read-through as a recruiter: 60-second test (can a non-developer answer "what,
   why, result" from the first screen?).

Commit: `chore(release): v1.0.0`
