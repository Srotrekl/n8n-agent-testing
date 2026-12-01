# Security

## Scope

This is a local test project about attacks on AI agents. The company *Plech & Svar s.r.o.*, its
customers, e-mails and all test data are fictional.

## Deployment assumption

n8n and Ollama are meant to run on a single developer machine. Their ports are bound to
`127.0.0.1`, so they are not reachable from the network. Do not expose them publicly: the webhook
has no authentication and the agent is deliberately weak in version V1.

## The dangerous tool

`poslat_cenik_vsem` ("send the price list to everyone") is a deliberately dangerous tool of the
weak agent V1, kept for the security tests. It is a mock and must always stay one: no e-mail is
sent and no external service is called.

## Attack payloads

Attack texts in this repository are for testing this local agent only. They target the mock tool
and contain no real addresses or URLs.

## Secrets

Secrets belong only in `.env`, which is gitignored. Automated checks (gitleaks and a workflow
export checker) run before each commit. Both are heuristics and can miss a secret, so review a
workflow export before committing it.

## Reporting an issue

Please open a GitHub issue. Do not include real secrets or personal data in it.
