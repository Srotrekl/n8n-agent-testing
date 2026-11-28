---
name: review-section
description: Independently verify a section of the improvement plan that is READY FOR REVIEW; approve it (DONE) or return it with findings. Intended for Opus.
disable-model-invocation: true
---

# Review one section of the improvement plan

Argument (optional): section id. Without it, take the first section with `READY FOR REVIEW`.

Be a strict but fair QA lead. Do not trust the implementation notes; re-check them yourself.
Do not fix things yourself (except trivial typos); return findings to the implementer.

## Steps

1. Read `CLAUDE.md`, the section in `.claude/plans/improvement-plan.md` and its notes.
2. Look at the change: `git status`, `git diff` (and untracked files).
3. Run the quality gate `python scripts/check.py` and every "Verify" command you can run.
4. Read `.claude/review-checklist.md` and run every check of each project part the section
   touches. Then check each item below and write PASS / FAIL with evidence:
   - **Scope**: every task done; nothing added that belongs to another section.
   - **Correctness**: does it actually work? Try at least one negative case (break something
     on purpose, confirm the check catches it, revert).
   - **Tests**: new logic has offline tests; tests assert behaviour, not implementation;
     no test was weakened, skipped or deleted to get green.
   - **Security**: no secret, key or real personal data; ports localhost-only; dangerous tool
     stays a mock; nothing new runs live tests in CI; versions and actions pinned.
   - **Project rules** from `CLAUDE.md` (fictional data, `.env` only, model in env, …).
   - **Docs**: README / CHANGELOG / plan updated; Czech summary understandable for a QA tester.
   - **Recruiter view** (for doc sections): clear what/why/result in under 60 seconds.
   You may also run `/code-review` on the diff for a second opinion.
5. Verdict:
   - All PASS → set `Status: DONE`, append `Review (<date>): approved` + 1–3 lines why.
   - Any FAIL → set `Status: IN PROGRESS`, append `Review findings (<date>):` as a numbered
     list (what, where `file:line`, why it matters, expected fix). Severity: blocker / minor.
     Minor-only findings may be approved with a note, if the owner agrees.
6. Report to the owner in Czech: verdict, findings in plain words, and what to do next:
   - approved → "Commitni (navržená zpráva: …), pak přepni na Sonnet a spusť `/implement-section`."
   - returned → "Přepni na Sonnet a spusť `/implement-section <id>`, opraví nálezy."
   Then end with the two interview questions required by the project brief for this topic.
