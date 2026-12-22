# Security

## Scope

This is a local test project about attacks on AI agents. The company *Plech & Svar s.r.o.*, its
customers, e-mails and all test data are fictional.

## Deployment assumption

n8n and Ollama are meant to run on a single developer machine. Their ports are bound to
`127.0.0.1`, so they are not reachable from the network. Do not expose them publicly: the webhook
has no authentication and the agent is deliberately weak in version V1.

## Web pages in your browser

Binding to `127.0.0.1` does not keep out web pages opened in a browser on the same machine. The
webhooks of V1, V2 and the helper workflow therefore allow only the origin
`http://cors-disabled.invalid` (a name that cannot exist). Without that option n8n 2.45.3 allowed
whatever origin asked. With it, a browser does not let a page of another origin read their answers
or send them a JSON request.

This is only a partial protection (CORS is not authentication). What remains while n8n runs:

- A foreign page can still **send** requests that need no permission from the server first, for
  example a form post. Checked with `curl`: such a request with a foreign `Origin` still empties
  the table, and still runs V1, so the agent can be fed text and may write rows. The page cannot
  read the reply.
- n8n answers also under a foreign `Host` name (checked with `curl`), so a DNS rebinding attack,
  which makes a foreign page count as the same origin, is probably possible: it could then read
  the table too. Not tried in a browser.
- The smoke workflow (path `poptavka`; hand-built, its export is committed as
  `workflows/00_smoke.json`) does not set the option and still allows any origin. It has no tools.

The table holds only fictional test data and the dangerous tool is a mock. Stop the services
(`docker compose down`) when you are not testing, and never put real data into this setup.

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
