---
name: implement-section
description: Implement the next section of the improvement plan (.claude/plans/improvement-plan.md), run the quality gate, and stop for review. Intended for Sonnet at medium effort.
disable-model-invocation: true
---

# Implement one section of the improvement plan

Argument (optional): section id, e.g. `S2`. Without it, take the first section whose status is
`IN PROGRESS` (review returned it), otherwise the first `TODO` whose dependencies are `DONE`.

## Steps

1. Read `CLAUDE.md` and `.claude/plans/improvement-plan.md`. Pick the section as above.
   If its "Depends on" sections are not `DONE`, stop and tell the owner which ones are missing.
2. If the section has `Review findings`, fix those first; they take priority over new tasks.
3. Run `git status`. If there are uncommitted changes not belonging to this section, stop and ask.
4. Set the section `Status: IN PROGRESS`.
5. Tell the owner in Czech, in 2–4 lines: what the section does and why, and whether Sonnet
   medium is enough (it is, unless the section says "Opus" or it is design work).
6. Implement ONLY the tasks of this section. If a task is unclear or a fact (a version, an env
   var name, a CLI flag) cannot be verified, ask instead of guessing. Pin every new version.
   For n8n UI work give click-by-click instructions, never edit workflow logic yourself.
7. Run the section's "Verify" commands that do not need the owner, and the quality gate
   `python scripts/check.py` (from S0 on; `git add -N` new files first, otherwise the hooks
   skip them). Fix until green. Never weaken a test, lint rule or
   check to make it pass; if you think a rule is wrong, stop and ask.
8. Walk the Global Definition of Done checklist. Add the `CHANGELOG.md` entry.
9. Set `Status: READY FOR REVIEW` and append under the section:
   ```
   Implementation notes (<date>):
   - files changed: ...
   - verify results: ... (paste command + PASS/FAIL)
   - needs owner: ... (steps the owner must do, e.g. docker, LAN check, push)
   ```
10. If you run as a subagent, skip this step: the main session starts the reviewer.
    Otherwise start the reviewer: Agent tool with `model: "opus"` (fresh agent, not a fork). Tell it to read
    and follow `.claude/skills/review-section/SKILL.md` for this section, not to commit, never to
    read `.env`, and to return its verdict, findings and the two interview questions in Czech.
    Give it facts only (section id, owner-approved exceptions, files outside the section),
    not your opinion of the quality. The owner asked for this after every section.
11. Report to the owner in Czech: what changed, why, the reviewer's verdict and findings, exact
    commands to verify and the suggested commit message. If returned, offer to fix the findings.
    Do NOT commit, do NOT start the next section.
