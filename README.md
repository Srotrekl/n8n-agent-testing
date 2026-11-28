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

`workflows/` n8n exports, `schemas/` JSON Schemas, `tests/` pytest, `datasets/` test inputs,
`reports/` local run results. Live agent tests are not run in CI.

## License

MIT
