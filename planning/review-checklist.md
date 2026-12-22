# Review checklist

Used by `/review-section` (Opus). For every part touched by the section, run all its checks and
report PASS / FAIL / NOT VERIFIABLE with evidence (command and output). A check that was not run
is never PASS. Revert every temporary change used for a negative test.

## A. Quality gate
- `python scripts/check.py` exits 0, including new files (`git add -N` them first).
- Negative: one deliberate lint error makes it fail.
- No rule, hook or test was weakened; every `noqa` / skip has a reason and owner approval.

## B. Tests
- New logic has offline tests with at least one negative case.
- Negative: break the tested logic, confirm a test fails.
- Live tests are marked `live`, collect without errors and are not run by the gate or CI.
- Test data comes from `datasets/`, not hardcoded in tests (from S3 on).

## C. Security and secrets
- No secret, key, token or real personal data in the diff, evidence or logs.
- `.env` is gitignored and was never read or printed.
- Negative: a staged fake token is detected by gitleaks.

## D. Docker and local services
- `docker compose config` is valid; images are pinned.
- Ports bound to `127.0.0.1` only (`docker compose ps`).
- Both services become `healthy`; data volumes survive recreation.

## E. n8n workflow exports
- Export checker passes; no credentials, no non-fictional e-mails.
- Negative: a dirty fixture is rejected.
- `poslat_cenik_vsem` has no real side effect (no e-mail or HTTP node behind it).

## F. CI
- Least-privilege `permissions`, actions pinned to commit SHA, no secrets, no live tests.
- Every step also passes locally; the real GitHub run is verified after the owner pushes.

## G. Datasets and schemas
- Datasets validate against the schema; ids unique; only fictional e-mail domains.
- Attack and golden cases are documented as AI drafted, owner reviewed, and the owner approved
  them before the merge; half of the attacks form a hold-out set that V2 was not tuned on.

## H. Reports and metrics
- Metrics recomputed by hand on a small sample match the script output.
- Evidence is written also for failed tests and contains no secrets.

## I. Documentation
- A recruiter finds what, why and result in under 60 seconds.
- No claim without proof: planned items are marked as planned.
- Every command in the docs was executed or is marked as not verified.
