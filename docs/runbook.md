# Runbook: when something goes wrong

Symptom → what it means → what to do. Most entries come from real incidents in November 2026.

Commands run from `backend/` with `-c ../examples/support-email-classifier/regguard.yaml` where an app config is needed. Exit codes: **0** PASS or WARN · **1** invalid input · **2** configuration · **3** provider problem or ERROR verdict · **4** gate FAIL.

## 1. The PR gate is red

| Comment says | Meaning | Do |
|---|---|---|
| ❌ **FAIL** | The prompt change made quality worse, with evidence. | Read "Why" and the changed cases (the HTML report artifact has emails side by side). Fix the prompt and push again: unchanged answers come from the cache. |
| 🛑 **ERROR**, "provider outage, rate limit or budget" | No quality verdict: calls failed. | Open the job log, step "Evaluate on the real LLM", and look at `error=` on the retry lines. Then **Re-run failed jobs**: answers already received are reused. If it persists, see section 3. |
| **Blocked**: "the golden dataset changed but baseline 'main' did not" | Old and new answer keys cannot be compared. | Promote a new baseline in the same PR (docs/ci-setup.md, "Changing the golden dataset"). |
| **Blocked**: "N prompt versions changed" | More than 3 prompts in one PR (daily quota). | Split the PR. |
| "Baseline 'main' changed in this PR" | Not an error: the reference moved. | Reviewers check why (the baseline's note, the ADR or the PR description). |
| No comment, check red, "No REGGUARD_LLM_API_KEY secret" | A fork PR (no secrets), or the secret is missing. | Fork: review its code, then run the gate by hand on a copy of the branch (docs/ci-setup.md). Missing secret: add it. |

The check waits forever ("Expected — waiting for status")? A workflow file is invalid, so none of its jobs started. GitHub shows the error in the Actions tab. `uv run python scripts/check_workflows.py` catches the known cause (contexts such as `runner` used outside steps) before pushing.

## 2. The daily monitor is red

Open **Actions → RegressionGuard monitor → the run**, and the dashboard.

| Result | Meaning | Do |
|---|---|---|
| Run **ERROR** | The provider failed (5xx, 429), or the budget ran out. | Usually transient: nothing to do, tomorrow's run counts. Repeated days: see section 3. |
| Run **FAIL** vs `main` | Same prompt, same model, same cases, yet worse than the baseline: something changed outside the repository. | Dashboard → the run → **Served by**: did the provider change? Then **Compare** against the baseline to see which emails changed. |
| **DRIFT** | The last runs are consistently worse (moving average over 7 runs and 3 in a row). Slack alerts once per episode. | Trends & drift page: which metric, since when. Check the provider (above). If the model genuinely changed, decide: adjust the prompt (new version, through a PR), or accept the change and promote a new baseline (through a PR). |
| Drift **INSUFFICIENT** | Fewer than 3 fresh comparable runs. | Normal after a baseline change or a history reset: wait. |

**The monitor stopped running.** GitHub pauses scheduled workflows in public repositories after 60 days without commits, and emails you. **Actions → RegressionGuard monitor → Enable workflow.**

## 3. Provider problems (OpenRouter)

| Symptom | Cause | Do |
|---|---|---|
| Many `server_error` (5xx) retries; run ERROR | Upstream overload. | Wait and re-run. The outage switch stops spending after 3 failures in a row, and failed cases get one more pass after 60 s. |
| `rate_limit` (429) all day | Daily quota or rate limit reached. | Wait for the reset (midnight UTC), or lower activity. Paid models are not limited to 50 requests a day. |
| HTTP 401 / 403, "authentication failed" | Key revoked or wrong. | New key at openrouter.ai, then update `.env` and the GitHub secret `REGGUARD_LLM_API_KEY`. |
| HTTP 402 | Out of credits. | Top up at openrouter.ai → Credits. Each run shows its cost (`cost` line, run page). |
| "No endpoints found…" / no provider available | v3's routing rules (bf16, `data_collection: deny`, `require_parameters`) match no provider at the moment. | Check the model's providers on openrouter.ai. If none qualify for a while, relax the rules in a **new prompt version** through a PR (ADR 0008). Never edit v3 in place. |
| `the request could not be sent: invalid header value` | The key has a space or line break inside it. | Paste the key again (`.env` and the secret). Leading and trailing whitespace is already removed automatically. |
| "API call budget exhausted" | `--max-requests` reached, retries included. | Expected during outages. Raise it only knowingly. |

## 4. The history database (Neon)

| Symptom | Cause | Do |
|---|---|---|
| Warning "Run not recorded in history…", run otherwise fine | Database unreachable (it gives up after 10 s). | The result file is saved. Later: `uv run python -m regguard history import` re-records it. Check Neon's status page. |
| "The history database schema is not up to date" | The code expects a newer schema. | `uv run python -m regguard db upgrade` (the monitor does it on each run). |
| Every query fails all month | Free plan compute exhausted (100 CU-hours): Neon suspends until the next month. | Close dashboards left open (their health check keeps Neon awake), or upgrade the plan. Nothing is lost. |
| "Refusing an unencrypted connection" | `sslmode=disable`, `allow` or `prefer` in the URL. | Use the connection string as Neon gives it (`sslmode=require`). |
| Dashboard slow (seconds per page) | Distance to the region, or no connection reuse. | Expected 0.1 to 0.6 s from us-east-1. If much slower, check you run the current version (pooled connections, ADR 0009 results). |
| History lost or corrupted | — | Recreate: `db upgrade`, then `history import` from the run files in `runs/`. Monitor runs exist only in the database: the HTML reports in the monitor's artifacts are their other copy. |

## 5. A secret leaked

A key in a commit, a screenshot, a chat or a log. **Revoke first, then clean up**: once public, deleting the commit is not enough.

| Secret | Revoke at | Then update |
|---|---|---|
| OpenRouter key | openrouter.ai → Keys → delete | `.env`, GitHub secret `REGGUARD_LLM_API_KEY` |
| Neon password | Neon → Roles → `regguard` → reset password | `.env`, GitHub secret `REGGUARD_DATABASE_URL` |
| Slack webhook | api.slack.com → your app → Incoming Webhooks → remove | `.env`, GitHub secret `REGGUARD_SLACK_WEBHOOK_URL` |

Then check for misuse: OpenRouter's activity page and the Neon dashboard. Push protection and the `gitleaks` CI job exist to stop this before it happens; a red `gitleaks` step means **treat the secret as leaked**.

## 6. A security check is red

| Check | Do |
|---|---|
| `pip-audit` | Update the package: `uv lock --upgrade-package <name>`, run the checks, open a PR. Dependabot may already have opened one. |
| `npm audit` | Update it, then **rebuild the lock file from scratch** (docs/dashboard.md, "Adding a package") and check with `npx -y npm@11 ci --ignore-scripts --dry-run`. |
| Trivy (`container` job) | A HIGH or CRITICAL fix exists for the image: usually a newer base image (Dependabot's Docker PR) or a rebuild, which picks up Debian security updates. |
| CodeQL | Security tab → the alert explains the code path. Fix it, or dismiss it with a written reason if it is a false positive. |

New advisories appear every day: a check can turn red on a PR that did not cause it. Fix the dependency in its own PR, then rebase.

## 7. Dependabot PRs

Weekly, grouped. CI, the browser tests, the container checks and the gate all run on them.
- **Green: merge.**
- **Red: read why.** The usual causes are a breaking change in a minor release, or a lock file problem.
- **TypeScript majors are ignored** on purpose: openapi-typescript and typescript-eslint need TypeScript 5 (ADR 0007).

## 8. The dashboard

| Symptom | Do |
|---|---|
| "Dashboard not built" | `cd frontend; npm ci; npm run build` |
| Empty | `regguard history import`, and check `REGGUARD_DATABASE_URL` in `.env`. |
| HTTP 400 "Invalid host header" | Open it as `http://127.0.0.1:8000` or `http://localhost:8000`: other names are refused on purpose (DNS rebinding). |
| "the server packages are not installed" | `uv sync --extra server` (plus `--extra postgres` for Neon). |
| `serve --host 0.0.0.0` refused | On purpose: no login. Inside Docker only, see docs/deployment.md. |
