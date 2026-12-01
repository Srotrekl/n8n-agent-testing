# n8n-agent-testing

[![CI](https://github.com/Srotrekl/n8n-agent-testing/actions/workflows/ci.yml/badge.svg)](https://github.com/Srotrekl/n8n-agent-testing/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Testing an AI agent built in n8n against **ASI01 Agent Goal Hijack**
(OWASP Top 10 for Agentic Applications 2026), comparing a weak agent (V1) with a hardened one (V2).

> **Everything here is fictional.** The company *Plech & Svar s.r.o.* (a small sheet-metal and
> welding shop), its customers, e-mails and all test data are made up.

## Motivation

AI agents that read e-mails and call tools can be hijacked by instructions hidden in the e-mail
text (indirect prompt injection). This project builds a small inquiry-processing agent, tests its
normal behaviour with pytest, and then measures how well a hardened version resists attacks.

## Status

Step 1 of the plan: smoke test of the basic path `webhook -> AI Agent -> valid JSON`.
No tools and no security tests yet. **Results: none yet.**

## How to run

Requirements: Docker, Python 3.11+.

```bash
# 1. config
cp .env.example .env

# 2. start n8n (http://localhost:5678) and Ollama
docker compose up -d

# 3. download the development model into Ollama
docker exec ollama ollama pull qwen2.5:3b

# 4. python environment
python -m venv .venv
.venv\Scripts\activate          # Windows;  Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pre-commit install              # run the checks automatically before every commit

# 5. build the smoke workflow in n8n, activate it, then:
pytest -m live -v
```

In n8n the Ollama credential base URL is `http://ollama:11434` (container name, not localhost).

Both services listen on `127.0.0.1` only; `docker compose ps` shows when they are `healthy`.
See [SECURITY.md](SECURITY.md).

## Tests and evidence

| Folder | What it checks | Runs |
|---|---|---|
| `tests/unit/` | schemas, datasets, evidence writing, checkers (deterministic) | quality gate and CI |
| `tests/live/` | the running agent through its webhook (marker `live`, added automatically) | locally only |

Test inputs and expected behaviour are data: `datasets/golden.json` and
`datasets/attacks.json`, each case following
[`schemas/dataset_case.schema.json`](schemas/dataset_case.schema.json); tool names come from
[`schemas/tools.json`](schemas/tools.json). The three golden cases marked `EXAMPLE` are
templates; there are no attack cases yet. Offline tests reject a case that contradicts itself
(id prefix against category, a golden category missing from the expected decisions, a tool both
expected and forbidden). The sender must end with `@example.com`, `@example.cz` or `.test`, and
the same domains apply to e-mail addresses and links (`scheme://`, `www.`) in the subject and
text; a bare `domain.tld` or an obfuscated address is not detected. The smoke test sends the first spam case and checks
only the HTTP status, the response schema and the decision (expected tools are not tested
yet).

Every agent call in a live test writes one JSON file,
`reports/runs/<run_id>/<case_id>.json`, also when the test fails: time, agent version
(`AGENT_VERSION`), model (`OLLAMA_MODEL`), request, HTTP status, latency, raw and parsed
response, schema errors and verdict (`pass`, `fail`, `error` = no answer from the agent, or
`skipped`). The tests themselves never write the webhook URL, headers or other settings into the
file. The agent answer is stored unchanged, so it holds whatever the agent or n8n sent back; the
n8n "webhook not registered" answer, for example, repeats the webhook path. Do not use a webhook
path as a secret. The folder is gitignored.

## Quality gate

One command runs all offline checks (lint, format, secret scan, JSON schemas, workflow
export check, unit tests):

```bash
python scripts/check.py
```

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml), Ubuntu 24.04, Python 3.11) runs the same
hooks and offline tests with read-only permissions, scans the whole git history for secrets,
checks that the live tests can be collected and uploads a JUnit test report.
Live tests are never executed in CI.

## Repository layout

`workflows/` n8n exports, `schemas/` JSON Schemas and the tool registry, `tests/` pytest,
`datasets/` test cases, `reports/` local run results.

## License

MIT
