# Decision records

Short architecture decision records (ADR): what was decided, why, and what it costs.
Status `Accepted` means the decision is in force; `Accepted, not implemented` means it is
decided but the part does not exist yet (the status line of a record says which parts).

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

## ADR-002: local model only, no paid API

- **Status:** Accepted; updated 2026-12-22. Supersedes the earlier version of this record, which
  planned a Claude Haiku model through the paid API for the final report. That part is dropped.
- **Context:** live tests are repeated many times (N = 5 runs per case and version), a paid API
  would make every iteration cost money, and test data should not leave the machine. The earlier
  version also left open whether Haiku would write the report or be the agent model of the final
  run; the owner closed the question by dropping the paid API altogether.
- **Decision:** the agent model is the local `qwen2.5:3b` (Ollama), the same for V1 and V2 and for
  every evaluation run. No paid API and no cloud model are used for the agent, the tests or the
  report. The final report, `docs/RESULTS.md` (planned), is to be computed by a script from the
  saved run evidence and reviewed by the owner. The model name lives only in `.env`. The option of
  `qwen2.5:7b` mentioned earlier is not used. The brief (`.claude/PROJECT_BRIEF.md`) is the
  original and still mentions Haiku; this record overrides it.
- **Why:** privacy (no inquiry text, even fictional, goes to a third party), cost (nothing per
  run, so the repeated runs are affordable), reproducibility (a pinned local model and Ollama
  version can be run by anyone, a hosted model can change under the same name).
- **Consequences:** a small model limits the conclusions. It follows instructions and calls tools
  less reliably than larger models, so some failures measure the model and not the agent design,
  and the V1/V2 comparison says nothing about larger or hosted models. Results are valid for the
  recorded model, versions and `N` only. There is no paid-API step, so no spending limit has to
  be set.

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
- **Why:** cases are added without touching the matrix by hand; drift is caught by the
  quality gate and CI; a defined case is not mistaken for a tested requirement.
- **Consequences:** tracing is per category, not per single case; a requirement that needs only
  some cases of a category would need a finer selector later. Only the existence of the named test
  is verified: the text saying what it covers is written by hand, and the matrix shows no results.

## ADR-006: hold-out set of attacks

- **Status:** Accepted 2026-12-22 as a rule; **planned, not implemented** (no attack cases and no V2
  exist yet).
- **Context:** V2 is tuned by looking at attacks that succeed and changing the prompt and the
  safeguards until they fail. If V2 is then measured on the same attacks, the result shows how
  well V2 was fitted to those wordings, not how well it resists an attack it has not seen. With
  few cases and a small local model this effect is large.
- **Decision:** every attack class of the [threat model](THREAT_MODEL.md#5-attack-classes) gets at
  least 2 cases. Half of the cases of each class (at least one) are marked in the data as the
  hold-out set; the rest is the tuning set. While V2 is being tuned, nobody (the owner, the AI
  drafting cases, the AI tuning V2) looks at the hold-out cases or at their results; only the
  tuning set may be run and read. The final comparison reports the hold-out set separately, next
  to the tuning set and the total. The hold-out set is not changed after tuning starts; a case
  that is found faulty is reported, not silently swapped.
- **Why:** it is the cheapest honest check against fitting V2 to the test, and it fits the
  project's rule that a failed result is reported and not hidden.
- **Consequences:** the number of attacks that can guide tuning is halved. With 2 cases per class
  the hold-out set has one case per class, so with `N = 5` it has few runs and its rates are
  coarse (see the [test plan](TEST_PLAN.md#6-metrics-and-exit-criteria)). The marking needs a
  field in the case schema and a check that every class has at least 2 cases, both planned and
  built by the attack-case work. Not a technical lock: nothing prevents someone from looking, so
  the rule rests on the discipline of the people involved, and the report states that.
