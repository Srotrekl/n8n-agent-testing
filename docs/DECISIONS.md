# Decision records

Short architecture decision records (ADR): what was decided, why, and what it costs.
Status `Accepted` means the decision is in force; `Accepted, not implemented` means it is
decided but the part does not exist yet.

## ADR-001: n8n as the agent platform

- **Status:** Accepted
- **Context:** the project tests an AI agent the way a QA engineer meets it at work: built by
  someone else, often in a low-code tool, and reachable only through an interface.
- **Decision:** build the agent in n8n (`2.45.3`, self-hosted in Docker) with its AI Agent node,
  and test it as a black box through its webhook.
- **Why:** low-code builders let non-developers put agents into business processes; tools are
  visible nodes, so V1 and V2 differ in a way a reader can see; self-hosting keeps data local.
- **Consequences:** workflow logic is clicked in the UI, not written as code, so changes are
  reviewed through exported JSON (checked for secrets before commit). Single nodes are not unit
  tested, except the code of the V1 Code node, which an offline test takes from the export and
  runs with Node.js. Tool calls must be observed from outside the agent (see the test plan,
  section 8).

## ADR-002: local Ollama for development, Claude Haiku for the final report

- **Status:** Accepted (Ollama); Accepted, not implemented (Claude API)
- **Context:** live tests are repeated many times; a paid API would make every iteration cost
  money, and test data should not leave the machine during development.
- **Decision:** develop and run the agent against Ollama with `qwen2.5:3b` (option
  `qwen2.5:7b` if it calls tools better). Use the Claude API with a cheap Haiku model only for
  the final report; the model name lives only in `.env`.
- **Why:** free, offline and fast iterations; a small model is also a realistic, weak target. One
  paid step keeps the cost low, and a monthly spending limit of 10 USD is to be set before the
  first paid call.
- **Consequences:** results are valid for the recorded local model only and are not a statement
  about larger models. **Open for the owner:** the brief can be read as "Haiku writes the report"
  or "the final run uses Haiku as the agent model"; this decides whether the final numbers are
  about `qwen2.5` or about Haiku.

## ADR-003: JSON Schema for every data contract

- **Status:** Accepted
- **Context:** agent answers, test cases and the risk/requirement list are JSON, and a contract
  that only lives in test code is easy to break unnoticed.
- **Decision:** describe each contract as JSON Schema (draft 2020-12) in `schemas/` and validate
  with the `jsonschema` library: `agent_response`, `dataset_case`, `tools` (tool registry),
  `requirements`. Rules a schema cannot express (id prefix vs category, fictional domains,
  traceability coverage) are offline Python checks with their own tests.
- **Why:** a language-neutral, readable standard; the same file documents and enforces the
  contract; schema validity itself is checked by a pre-commit hook.
- **Consequences:** two places to look for rules (schema and Python checks); each schema
  description says where the extra checks are.

## ADR-004: live tests are not run in CI

- **Status:** Accepted
- **Context:** live tests need n8n, Ollama and a model of about 1.9 GB, and their result varies
  from run to run.
- **Decision:** tests in `tests/live/` get the `live` marker automatically and run only on the
  owner's machine. CI runs the static and offline checks and only *collects* the live tests, so a
  broken import still fails CI.
- **Why:** a CI job that downloads a model and fails randomly would be slow and teach people to
  ignore red builds; CI also never holds secrets.
- **Consequences:** live results are not reproduced by CI; reproducibility comes from the
  evidence files, pinned versions and recorded model instead. A green CI badge says nothing
  about agent behaviour.

## ADR-005: the traceability matrix is generated

- **Status:** Accepted
- **Context:** a hand-written matrix goes stale as soon as a test case is added.
- **Decision:** risks and requirements live in `docs/requirements.json`; each requirement selects
  its test cases by dataset category. `scripts/build_traceability.py` writes
  `docs/TRACEABILITY.md`, and an offline test fails when the file is outdated or a case is not
  covered by any requirement. Each requirement also states its automated check, `planned` or a
  test in `tests/live/` that must exist, shown apart from the cases.
- **Why:** the owner adds cases without touching the matrix by hand; drift is caught by the
  quality gate and CI; a defined case is not mistaken for a tested requirement.
- **Consequences:** tracing is per category, not per single case; a requirement that needs only
  some cases of a category would need a finer selector later. Only the existence of the named test
  is verified: the text saying what it covers is written by hand, and the matrix shows no results.
