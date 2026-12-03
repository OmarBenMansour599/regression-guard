# Security policy

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private reporting instead: the **Security** tab → **Report a vulnerability**. Only the maintainer sees it.

Include:
- what is affected (CLI, dashboard/API, container image, CI workflows);
- how to reproduce it;
- what an attacker could do.

This is a one-person project: expect a first answer within a week, and a fix or a decision as fast as the severity requires. Reports about the latest `main` are in scope.

## What the project protects, and how

| Asset | Protection |
|---|---|
| **API keys and connection strings** (OpenRouter, Neon, Slack) | Only in a local `.env` (git-ignored) and GitHub secrets, never in the repository. Hidden from logs, reprs and error messages; whitespace from pasting is removed, and a malformed key fails fast without being echoed. `gitleaks` scans the whole history in CI, and GitHub push protection blocks pushes that contain keys. |
| **Email text in the golden dataset and run results** | The dataset is hand-written and synthetic, with personal-data checks (`dataset validate`). Slack messages and PR comments never contain email text or model answers. |
| **The dashboard and its API** | **Local only and read-only.** It listens on `127.0.0.1`, refuses other `Host` names (DNS rebinding), offers no write routes, sends no CORS headers, and sets a strict Content-Security-Policy with no inline scripts. Email text is always rendered as text. `serve --host 0.0.0.0` is refused outside the container image, whose port is published on `127.0.0.1` only. |
| **The history database** | TLS required for any remote host (`sslmode=require`; weaker modes are refused). A dedicated database role. 10-second connection timeout. |
| **CI and the PR gate** | `pull_request` only, never `pull_request_target`; minimal token permissions; values from PRs reach shells only through environment variables (checked by `scripts/check_workflows.py`). Fork PRs get no secrets and fail closed. Actions and images are pinned to commit SHAs and digests. |
| **Dependencies and image** | Locked versions; `npm install` never runs package scripts (`.npmrc`). CI runs pip-audit, npm audit, Trivy (image) and CodeQL. Dependabot proposes updates weekly. The image runs as a non-root user, without pip or build tools, with a read-only root filesystem in the compose stack. |
| **LLM data handling** | The gate's model is routed only to providers that do not train on the data (`data_collection: deny`, ADR 0008). Emails are treated as untrusted data in prompts: instructions inside them are ignored. |

## Known limits

- The dashboard has **no login**. It must never be exposed to a network (ADR 0007, ADR 0009).
- Secret scanning cannot recognise every kind of secret. If one leaks, **revoke it first** (docs/runbook.md, section 5).
- Scanners report known vulnerabilities only.
