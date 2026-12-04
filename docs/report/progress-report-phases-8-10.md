# RegressionGuard: Progress Report (Phases 8 to 10)

**Project:** Model Regression Detection System ("RegressionGuard")
**Author:** Omar Ben Mansour
**Period covered:** 20 November to 3 December 2026
**Status:** Phases 8 to 10 complete (automatic gate in GitHub, web dashboard, paid gate model,
container image, shared history database, security scanning, runbook). Phase 11 (documentation
and demo) is complete apart from recording the video.
**Previous reports:** `docs/report/progress-report.md` (Phases 0 to 4) and
`docs/report/progress-report-phases-5-7.md` (Phases 5 to 7). A short summary of the whole
project is in `docs/report/project-summary.md`.

---

## Contents

1. The project in one page
2. Key words explained (new in these phases)
3. How the system works now (big picture)
4. Technology choices and why
5. What was built, phase by phase
6. New and changed files, by area
7. Real results obtained
8. Difficulties met and how they were solved
9. Important design decisions
10. Quality: how we know it works
11. What remains to do
12. How to run it
13. Appendix: pull request history

---

## 1. The project in one page

### Reminder: the problem and the solution

An LLM application is controlled by a **prompt** and a **choice of model**. Changing either
can silently make the application worse. RegressionGuard is an **automated testing system for
LLM behaviour**: it runs the application on a human-checked answer key (the *golden dataset*),
scores the answers, compares them with a trusted earlier version (the *baseline*), and raises
an alarm when quality drops.

The example application is still the **customer-support email classifier**: it reads a
customer email and returns a **category** (`billing`, `technical`, `account`, `general`) and a
**one-sentence summary**.

### Where we were at the end of Phase 7

The whole regression-detection loop worked, but only when a person typed the commands. Results
lived in files and in a database on one PC, and the team could read them only as HTML reports
or Slack messages.

### What Phases 8 to 10 added

| Phase | Question it answers | In one sentence |
|---|---|---|
| **9** | "Can a bad prompt reach production?" | GitHub now runs the evaluation on every pull request that changes a prompt, posts the verdict as a comment, and **blocks the merge** on FAIL or ERROR. A daily job checks for drift. |
| **8** | "Can I see what happened without a terminal?" | A **web dashboard** on the developer's PC: runs, run details, comparisons side by side, trends and drift, baselines and prompts. |
| **Gate model** | "Can we trust the gate's model?" | The gate moved from a free, often overloaded model to the **paid** version of the same model, pinned to providers that use full precision and keep no data. About $0.0005 per run. |
| **10** | "Can it run anywhere, safely, with one shared history?" | A hardened **container image**, a **shared history database** in the cloud (Neon), **security scanners** in CI, and a **runbook** for incidents. |

### Where we are now

> Every change to a prompt goes through a pull request, and GitHub refuses to merge it if
> RegressionGuard finds a real regression. This was verified on GitHub with a deliberately bad
> prompt: FAIL, the same 4 broken emails as in the local demo, comment posted, merge blocked.
> A daily job runs the production prompt to detect drift and records the result in a shared
> cloud database, which the local dashboard reads. The project is public, documented, and
> scanned for vulnerabilities on every change.

---

## 2. Key words explained (new in these phases)

The words from the earlier reports (LLM, prompt, golden dataset, baseline, verdict, drift...)
are not repeated here.

| Term | Simple meaning |
|---|---|
| **Pull request (PR)** | A proposal to merge a set of changes into the main branch. Others can review it, and automatic checks run on it. |
| **GitHub Actions, workflow, job** | GitHub's automation service. A *workflow* is a YAML file describing *jobs* (lists of commands) that run on GitHub's machines, on events such as "a pull request was opened". |
| **Required check, ruleset** | A *ruleset* is a set of rules on a branch. A *required check* must be green before a pull request can be merged. |
| **Fork** | A copy of the repository made by someone else. Pull requests from forks get no secrets, for safety. |
| **GitHub secret** | A password or key stored by GitHub and given to workflows as an environment variable, never shown in logs. |
| **Artifact** | A file a workflow keeps after it finishes (here: the HTML reports), downloadable for a few days. |
| **Fail closed** | When something goes wrong (no key, provider down), the gate blocks instead of letting the change through. |
| **Outage switch, second pass** | After 3 failures in a row the run stops calling the provider (it is clearly down); a minute later the failed cases get one more try. |
| **API (web API)** | A set of web addresses that return data (here JSON) to programs, such as the dashboard. |
| **Frontend, backend** | The frontend is what runs in the browser (the dashboard). The backend is the Python program that serves it data. |
| **SPA (single-page application)** | A web app that loads once and then changes pages instantly in the browser, asking the server only for data. |
| **TypeScript** | JavaScript with types, which catch many mistakes before the code runs. |
| **OpenAPI** | A standard description of a web API. Here it is generated from the Python code, and the TypeScript types are generated from it, so both sides always agree. |
| **Accessibility, WCAG, axe** | Making a website usable by everyone, including people using screen readers or keyboards. WCAG is the standard; axe is a tool that tests pages against it. |
| **End-to-end (e2e) test** | A test that drives a real browser through the real application, like a user would. |
| **Container, image, Docker** | An *image* is a sealed package of a program with everything it needs. A *container* is a running copy of it. Docker builds and runs them. |
| **Docker Compose** | A file that starts several containers together (here: a database and the dashboard). |
| **Digest pinning** | Referring to an image or a GitHub action by the fingerprint of its exact content, so it cannot change silently. |
| **Non-root user** | Running a program without administrator rights, so a flaw in it can do less damage. |
| **Hosted database, Neon** | A PostgreSQL database run by a cloud company (Neon), reachable from anywhere with a password. |
| **TLS** | The encryption used by HTTPS. Here it protects the connection to the database. |
| **Connection pool** | Keeping database connections open for reuse, instead of opening a new one (slow, far away) for every request. |
| **Latency, round trip (RTT)** | The time a message takes to go somewhere and back. From this PC to Neon's server in the USA: about 113 ms. |
| **Supply chain** | Everything the project depends on: libraries, base images, GitHub actions. A flaw in any of them is a flaw in the project. |
| **Vulnerability scanner** | A tool that compares the versions used with lists of known security flaws: pip-audit (Python), npm audit (JavaScript), Trivy (container image). |
| **CodeQL** | GitHub's code analysis, which looks for security bugs in the code itself. |
| **gitleaks** | A tool that searches the whole git history for leaked passwords and keys. |
| **Dependabot** | A GitHub robot that opens pull requests to update dependencies. |
| **Provider routing, quantization, bf16** | OpenRouter sends each request to one of several companies (providers) that host the model. Some run it in reduced precision (*quantization*) to save cost, which changes answers. *bf16* is full precision for this model. |
| **Runbook** | A written guide: "if you see this symptom, it means this, do that". |

---

## 3. How the system works now (big picture)

### 3.1 A prompt change, from pull request to merge

1. A developer changes a prompt file (or adds a new version) and opens a **pull request**.
2. GitHub starts the workflow **RegressionGuard gate**. Its first step lists the changed files
   and asks `regguard ci plan` which prompt versions they affect. Changes to documentation or
   code alone need no evaluation. A changed dataset without a new baseline is **blocked**: the
   old and new answer keys cannot be compared.
3. For each affected prompt (at most 3 per pull request), it runs the evaluation on the **real
   model**, on the same 12 cases as the baseline, with a hard cap of 30 API calls. Answers
   already received earlier are reused from a cache, so pushing a fix re-runs only what changed.
4. `regguard ci summarize` combines the verdicts and writes a **comment on the pull request**
   (updated in place on each push, never duplicated). The HTML reports are kept as artifacts.
5. The check's result is the verdict: **PASS or WARN** green, **FAIL or ERROR** red. The
   ruleset makes the check **required**, so a red check blocks the merge.

### 3.2 The daily monitor

Every day at 06:17 UTC, the workflow **RegressionGuard monitor** runs the production prompt
with **fresh** answers (no cache, since a cached answer cannot drift), compares it with the
baseline, records it in the shared history database, and runs drift detection. Slack is
alerted on FAIL, ERROR, or the start of a drift episode.

### 3.3 The dashboard

`regguard serve` starts a small web server on the developer's own PC (address `127.0.0.1`,
reachable only from that PC). It serves the dashboard and a **read-only** API over the history
database, which can be the local SQLite file or the shared Neon database. The dashboard never
changes anything: where an action is useful (promoting a baseline, for example), it shows the
command to type.

### 3.4 How the code is organised now

The same layered "modular monolith". One new layer, `api`, sits beside `cli` at the top. The
rule "each layer only uses the layers below it" is still checked automatically on every change.

```
  cli | api      what the user types | the dashboard's web API
  services       use cases: run, compare, history, drift, report, notify, CI, dashboard
  evaluation | comparison | reporting | notifications
  metrics        scoring answers
  apps           the application under test (email classifier)
  prompts | datasets | storage
  providers      talking to the AI service
  core           shared building blocks (types, settings, gate rules, errors, logging)
```

The dashboard lives in a separate `frontend/` folder (TypeScript). It is built into static
files that the Python package serves, so users need no Node.js once it is built.

---

## 4. Technology choices and why

Only the additions since the last report are listed.

| Need | Choice | Why this one |
|---|---|---|
| Automation | **GitHub Actions** | Built into GitHub, free for public repositories, and the CLI already does all the work. |
| Merge enforcement | **Public repository + ruleset** | On GitHub's free plan, rulesets only work on public repositories. The repository was checked for secrets and personal data before going public. |
| Web API | **FastAPI** + uvicorn | Typed, fast, and generates the OpenAPI description used by the frontend. Optional: installed only with the `server` extra. |
| Dashboard | **Vite + React + TypeScript**, served by FastAPI | Replaced the planned Next.js (ADR 0007): a static app needs no Node.js server, so the whole tool remains one Python package. |
| Styling and components | **Tailwind CSS** + **shadcn/ui** | Clean, consistent design, with the component code copied into the project (no hidden dependency). |
| Data fetching | **TanStack Query** | Caches API answers, so going back to a page is instant. |
| Charts | **Recharts**, loaded only on the Trends page | Mature; loading it on one page keeps the other pages light. |
| Browser tests | **Playwright** + **axe** | Real browsers (Chromium in CI, Edge locally) and automatic accessibility checks. |
| Gate model | **Paid Gemma 4 26B**, pinned to bf16 providers that do not keep data (ADR 0008) | The free version was overloaded three times in five days. Same model, about $0.0005 per run. |
| Container | **Docker**, multi-stage build | One reproducible package for the CLI, the API and the dashboard. |
| Shared history | **Neon** (hosted PostgreSQL, free plan) | Free, standard PostgreSQL, scales to zero when unused. The code already supported PostgreSQL. |
| Database driver | **psycopg 3** (binary) | The standard modern PostgreSQL driver for Python; works under Smart App Control. |
| Security scans | **pip-audit, npm audit, Trivy, gitleaks, CodeQL, Dependabot** | Each covers one part of the supply chain: Python packages, JavaScript packages, the image, the git history, the code, and updates. |

Deliberately **not** added: a login system, a public web server, Kubernetes, a separate
Node.js server, a task queue. The dashboard stays on the developer's PC (ADR 0009).

---

## 5. What was built, phase by phase

Phase 9 was done before Phase 8 (your choice): the automatic gate is the core value of the
project, and everything it needed already existed.

### Phase 9: The automatic gate in GitHub

**Goal:** a prompt change cannot be merged if it makes quality worse (ADR 0006).

**What we built:**

- **`regguard ci plan`** turns the list of changed files into the prompt versions to evaluate:
  - a changed or new prompt file → that version;
  - a changed configuration or baseline → the baseline's prompt again;
  - a changed dataset without a new baseline → **blocked**;
  - more than 3 prompt versions in one PR → blocked (protects the daily quota).
- **`regguard ci summarize`** collects the verdicts and writes the PR comment. A hidden marker
  lets the workflow update its own comment instead of adding a new one on every push.
- **The gate workflow** (`.github/workflows/evaluate.yml`):
  - runs only on `pull_request` events, never `pull_request_target` (that event would give
    secrets to code from forks);
  - minimal permissions, actions pinned to exact commits;
  - the response cache is saved in GitHub's cache;
  - the AI judge is off in PR runs (cost and speed); a manual run can turn it on;
  - pull requests from forks get no secret and **fail closed**.
- **The monitor workflow** (`.github/workflows/monitor.yml`): daily fresh run, drift check,
  Slack alerts.
- **`docs/ci-setup.md`**: secrets, ruleset, how to change the dataset or the baseline safely.

**Security incident (22 November), fixed the same day.** The first gate run failed on all 30
calls. The GitHub secret had been pasted with a line break at the end. The HTTP library refused
the request and its error message **contained the key itself**, which was then stored in the
result file and the report artifact. Fixes:
- whitespace around keys is removed, and a key with a space inside is refused without being
  printed;
- this error now has a fixed message, and keys are removed from any other provider error;
- an error that will repeat on every call stops the run after 1 call instead of 30.

You deleted the artifact and replaced the key.

**Outage switch and second pass (24 November).** The free model's provider failed three times
in five days. Now, after 3 failed attempts in a row, the run stops calling (no budget wasted),
and the failed cases get one more try after 60 seconds. The gate still fails closed if they
fail again.

**Result:** verified end to end on GitHub (section 7.1). 387 tests.

### Phase 8: The web dashboard

**Goal:** a fast, good-looking, accessible dashboard to explore runs and verdicts without a
terminal (ADR 0007). Read-only and local only.

| Step | What we built |
|---|---|
| **8a** Spike | Checked that every tool (Vite, React, Tailwind, Vitest, ESLint, FastAPI...) works under Windows Smart App Control before writing any code. Result: yes, if npm never runs install scripts. |
| **8b** API | `services/dashboard_service.py` (read-only queries) and `api/app.py`: GET routes only, no CORS, a strict Content-Security-Policy, and a check of the `Host` name (against "DNS rebinding" attacks from malicious websites). `regguard serve` refuses to listen on the network. `regguard openapi` writes the API description. |
| **8c** Skeleton | The frontend project, typed API client generated from OpenAPI, design tokens (colours for PASS/WARN/FAIL/ERROR, light and dark), sidebar, theme switch, and the Overview page. CI job `frontend`. |
| **8d** Pages | Runs (filters in the address bar), run detail (every case with the email, the expected answer and the model's answer), Compare (verdict, reasons, metric changes, changed cases side by side), Trends and drift (chart and drift table), Baselines and prompts. |
| **8e** Polish | Compression and caching (the first page load fell from 582 to 174 kB). Browser tests on every page in light and dark mode, with no console errors and an accessibility audit. The accessibility problems found were all fixed. `docs/dashboard.md`. |

**Result:** 27 frontend unit tests, 15 browser tests, every page checked in light and dark mode
and at phone width.

### The gate model switch (ADR 0008)

**Goal:** a gate that does not fail because of a free provider's outages.

You bought $10 of OpenRouter credits. Prompt **v3** is v1's exact text on the **paid** Gemma 4
26B, with routing rules:
- only **bf16** (full precision), so answers do not change with the cheapest provider of the day;
- `data_collection: deny`: no provider that may train on the emails;
- `require_parameters`: only providers that honour JSON mode and the random seed.

Two providers qualify (CoreWeave and Parasail). RegressionGuard now records **which provider
served** each run and **what it cost**, shown in the CLI and on the dashboard. The judge stays
on a free model, since it is not gating. v3 was compared with v1 (PASS), then promoted as the
new baseline through a pull request.

### Phase 10: Hosting and hardening (ADR 0009)

You chose option A: the dashboard stays on your PC (no login, no public server), with **one
shared history** for the daily monitor and your local runs.

| Step | What we built |
|---|---|
| **10a** Container | `Dockerfile`: Node.js only builds the dashboard; the final image is Python only. It runs as a non-root user, with base images pinned by digest and a health check. `docker-compose.yml` adds a local PostgreSQL. The dashboard container has a read-only file system, no Linux capabilities, and its port is published on `127.0.0.1` only. CI job `container` checks all of this. |
| **10b** Shared history | Neon PostgreSQL. Encryption is required for any remote database (weaker settings are refused), and connections give up after 10 seconds. The monitor writes to Neon when its secret is set. `docs/deployment.md`. |
| Run source | Every run records how it started: by you, by the PR gate, or by the monitor. Shown in a **Source** column. |
| **10c** Scans | CI job `security` (pip-audit, npm audit, gitleaks), Trivy on the image, CodeQL, and Dependabot. Every scanner was run locally first; the problems found were fixed (section 7.4). The dashboard on Neon was made 10 times faster (section 7.3). |
| **10d** Runbook | `docs/runbook.md` (symptom → meaning → action, built from the real incidents) and `SECURITY.md` (how to report a flaw privately, what is protected and how). |

### Phase 11 so far: documentation and demo

- **11a:** `docs/architecture.md` with 7 diagrams, a documentation index, and a note on the
  original plan listing what the decisions later changed.
- **11b:** the README (pitch, quickstart without any API key, screenshots), the MIT license.
  Following the README in a fresh copy found 2 bugs, both fixed (section 8).
- **11c:** `docs/demo.md`, a reproducible demo scenario and a 3-minute video script.
- **11d:** this report and the project summary.

---

## 6. New and changed files, by area

### 6.1 Repository root

| File | Purpose |
|---|---|
| `README.md`, `LICENSE` | Project presentation and quickstart; MIT license. |
| `SECURITY.md` | How to report a vulnerability privately; protections and known limits. |
| `Dockerfile`, `.dockerignore` | The container image (the `.env` file can never enter it). |
| `docker-compose.yml` | Local PostgreSQL + dashboard, hardened. |
| `.env.example` | New settings: local database password, `serve_bind_all` (container only). |
| `CLAUDE.md` | Status log after every step. |

### 6.2 GitHub configuration (`.github/`)

| File | Purpose |
|---|---|
| `workflows/evaluate.yml` | **New.** The PR gate (check "RegressionGuard gate"). |
| `workflows/monitor.yml` | **New.** The daily drift monitor, with the shared database. |
| `workflows/ci.yml` | New jobs: `frontend`, `e2e`, `container` (with Trivy), `security`. |
| `workflows/codeql.yml` | **New.** Code analysis for Python, TypeScript and the workflows. |
| `dependabot.yml` | **New.** Weekly update proposals for Python, npm, Docker and actions. |

### 6.3 Backend (`backend/src/regguard/`)

| File | Status | Purpose |
|---|---|---|
| `api/app.py` | **new** | The dashboard's web server: routes, security headers, compression, caching rules, serving the built dashboard. |
| `services/ci_service.py` | **new** | Gate planning, verdict collection, PR comment. |
| `services/dashboard_service.py` | **new** | Read-only queries for the dashboard. |
| `services/history_service.py` | changed | One shared connection pool per remote database. |
| `services/run_service.py` | changed | Outage switch and second pass settings; the mock provider is not rate-limited. |
| `evaluation/executor.py` | changed | Outage switch, abort on non-repeatable errors, cost of fresh calls. |
| `evaluation/runner.py` | changed | Second pass; records providers and costs. |
| `providers/openai_compatible.py` | changed | Reads the serving provider and the cost; never stores the key in errors. |
| `storage/db/session.py` | changed | PostgreSQL addresses, required encryption, 10-second timeout, pooling. |
| `storage/db/repository.py` | changed | Dashboard queries; faster reads (no transaction, large columns loaded only when needed). |
| `storage/db/models.py` | changed | Times always returned in UTC. |
| `core/config.py` | changed | Keys cleaned of whitespace; database address hidden; new settings. |
| `core/types.py` | changed | Run trigger (manual, CI, schedule), serving providers, costs. |
| `cli/main.py` | changed | New commands: `ci plan / summarize / baseline-prompt`, `serve`, `openapi`; new options: `--trigger`, `--cases-from-baseline`. |
| `web/` | generated | The built dashboard (not stored in git). |

### 6.4 Frontend (`frontend/`)

| Folder or file | Purpose |
|---|---|
| `src/routes/` | The 6 pages: overview, runs, run detail, compare, trends, baselines. |
| `src/components/` | Shared parts: comparison view, case detail, runs table, trend chart, sidebar, and the shadcn/ui building blocks. |
| `src/lib/` | Formatting (numbers, costs, rounding like Python), metric labels and help texts. |
| `src/api/` | The generated API types and the typed client. |
| `e2e/smoke.spec.ts` | The browser tests. |
| `package.json`, `.npmrc` | Exact versions; npm never runs install scripts. |

### 6.5 Example application and documentation

| File | Purpose |
|---|---|
| `prompts/classify/v3.yaml` | The production prompt: v1's text on the paid, pinned model. |
| `baselines/main.json` | The baseline, now a v3 run. |
| `docs/adr/0006` to `0009` | Decisions: CI gate, dashboard stack, paid gate model, hosting. |
| `docs/architecture.md`, `docs/README.md` | How the system fits together; documentation index. |
| `docs/ci-setup.md`, `dashboard.md`, `deployment.md`, `runbook.md`, `demo.md` | Guides for each task. |
| `docs/demo/v4-short.yaml` | The prompt used in the demo (outside `prompts/`, so never evaluated by accident). |

### 6.6 Tests

New: `test_ci_service.py`, `test_api.py`, `test_dashboard_service.py`, browser tests, frontend
unit tests. Extended: database (PostgreSQL addresses, encryption, timeout, UTC times),
executor (outage switch, cost), provider (routing, key never stored), history (shared pool),
CLI (trigger), prompts (v3 and the demo prompt). A new check (`scripts/check_workflows.py`)
validates the workflow files themselves.

---

## 7. Real results obtained

### 7.1 The gate on GitHub

| Date | Event | Result |
|---|---|---|
| 22 Nov | First gate run, by hand | ERROR, all calls refused: the key incident (section 5). Fixed, key replaced. |
| 22 Nov | Same run, after the fix | ERROR (2 server errors of 12, above the 10% limit), then **PASS** on "re-run failed jobs": the 10 answers already received came from the cache. |
| 24 Nov | Demo PR touching `v2` | First attempt ERROR (provider down on 27 of 30 calls). After the outage fix: **FAIL**, the same 4 emails as the local demo of 12 November (0012, 0015, 0017, 0023: format valid 100% → 66.7%, p = 0.062, below the 95% floor). Comment posted, required check red, **merge blocked**. |
| 26 Nov | PR moving the baseline to v3 (#9) | **PASS**. Two summaries were worded differently from the local run (the provider is not perfectly repeatable; informational metric). A latency warning on GitHub's slower machines, for information only. |

### 7.2 The paid gate model (26 to 27 November)

v3 compared with the old baseline (v1, free model): **PASS**, 12 of 12 correct, served by
Parasail, **0 retries**, median latency 0.9 s, **$0.00071** for the whole run. The judge
reused 8 of its 12 cached grades: those summaries were word-for-word identical to the free
model's, as expected from the same model in the same precision. Tokens per case rose from 412
to 445 (+8%), due to how this provider counts tokens.

### 7.3 Dashboard speed

| Measure | Before | After |
|---|---|---|
| First page load (data sent) | 582 kB (not compressed) | **174 kB** |
| Page ready (local SQLite) | | about 110 ms |
| Each API request with Neon (USA, 113 ms away) | **3 to 6 s** | **0.1 to 0.6 s** |
| Health check with Neon | 2,866 ms | 121 ms |
| Runs list with Neon | 5,012 ms | 556 ms |

The Neon slowness came from opening a new encrypted connection for every request (about
2.5 s each). Fixed with a shared connection pool, read-only requests without a transaction,
and the large result column loaded only when needed.

### 7.4 Security scans (first run, 3 December)

| Scanner | Found | Done |
|---|---|---|
| pip-audit (Python) | nothing | |
| npm audit | a critical flaw in a development tool (`cross-spawn` 7.0.6) | updated to 7.1.2 |
| Trivy (image) | 6 high-severity flaws: pip's bundled libraries and a Debian library | pip removed from the image, Debian updates applied; the image also lost 77 MB (382 → 305 MB) |
| gitleaks (history) | no leak in 30 commits | |
| CodeQL | runs on GitHub only | results appear in the repository's Security tab |

### 7.5 Shared history

You created the Neon database; `db upgrade` and `history import` loaded **14 runs and 6
comparisons**. The monitor, run by hand on GitHub, recorded its run in Neon, and the local
dashboard displayed it. Goal of Phase 10 met: one history for everyone.

### 7.6 The README, tested in a fresh copy

Following the README word for word in a fresh copy, with no API key: install, dataset check,
an evaluation with the offline mock model (**FAIL**, exit code 4, as the README says),
report, dashboard build, dashboard. About 21 seconds of commands with cached downloads.

---

## 8. Difficulties met and how they were solved

| # | Difficulty | Cause | Solution |
|---|---|---|---|
| 1 | Branch protection unavailable | GitHub's free plan has no rulesets for private repositories. | The repository became public, after checking that no secret or personal data was in any commit. |
| 2 | **The API key ended up in a result file** | A pasted line break in the secret; the HTTP library's error message quoted the key. | Keys cleaned and validated; fixed error message; keys removed from all provider errors; the key was replaced. Rule: provider error texts are never stored unchecked. |
| 3 | 30 calls wasted on an error that repeats on every call | The run retried an error that can never succeed. | Such errors are marked "fatal" and stop the run after 1 call. |
| 4 | The first changed file was missed by the plan | Windows PowerShell 5.1 writes an invisible "BOM" mark at the start of files. | The mark is removed; a test covers it. |
| 5 | Three free-provider outages in five days | The free model's servers were overloaded. | Outage switch and second pass, then the paid, pinned model (ADR 0008). |
| 6 | The npm lock file was incomplete, twice | Adding packages one by one leaves out some optional dependencies. | Rule: after adding packages, rebuild the lock file from scratch, then check it with a strict `npm ci` dry run on npm 11 and 12. |
| 7 | All CI checks stuck on "waiting for status" | One invalid line made the whole `ci.yml` invalid, so no job started. | Fixed, and `scripts/check_workflows.py` now catches this kind of error before pushing. |
| 8 | Accessibility problems | Low contrast in places, tabs used without panels, a misplaced attribute. | All fixed; the browser tests now run an accessibility audit on every page. |
| 9 | Occasional "No response returned" errors | A FastAPI helper class misbehaves when the browser cancels a request. | Security headers set by a simpler, lower-level component. |
| 10 | A misleading zig-zag on the trends chart | Runs of different prompt versions and failed runs were joined by one line. | One line per prompt version; failed and empty runs left out, with a note. |
| 11 | p = 0.063 on the dashboard, 0.062 in the CLI | JavaScript and Python round numbers differently. | The dashboard rounds like Python. |
| 12 | An unreachable database froze runs for about 130 s | No connection timeout on Windows. | 10-second timeout; the run continues with a warning. |
| 13 | Dashboard on Neon: 3 to 6 s per page | A new encrypted connection per request, 113 ms away. | Shared connection pool, read-only requests without a transaction, large column loaded only when needed. |
| 14 | Vulnerabilities in the image | pip's bundled libraries and an outdated Debian library. | pip removed from the image, security updates applied. |
| 15 | CodeQL action could not be pinned to its version tag | The tag points to a tag object, not a commit. | Pinned to the commit itself. |
| 16 | The quickstart's offline run took 93 s | The rate limit for the real API also applied to the offline mock. | The mock is not rate-limited: 1.1 s. |
| 17 | The dashboard showed local runs 1 hour off | SQLite drops the time zone; the browser then read UTC times as local times. | Times are always returned in UTC; a test checks it on SQLite and PostgreSQL. |

---

## 9. Important design decisions

| Decision | Reason |
|---|---|
| **The gate runs the CLI, never a server** | CI must work with only the repository and a key; no service to keep running. |
| **`pull_request` only, never `pull_request_target`** | The latter would give secrets to code written by strangers. |
| **Fail closed** | An outage or a missing key must block a change, never let it through unchecked. |
| **Judge off in PR runs** | It is not gating yet; it would double cost and time. |
| **At most 3 prompt versions per PR** | Protects the daily quota; split larger PRs. |
| **The dashboard is read-only** | Promoting a baseline or running an evaluation stays a deliberate, reviewed action (through the CLI and pull requests). |
| **The dashboard stays on the PC (no login)** | It shows email text. A public dashboard would need a login, HTTPS and a host, which nobody needs yet (ADR 0009). |
| **Vite + React instead of Next.js** | One Python package serves everything; no Node.js server to run (ADR 0007). |
| **Types generated from the API description** | The dashboard and the API cannot disagree without the build failing. |
| **Paid model, one precision, no data collection** | Reliable, reproducible gate results for about $0.0005 a run; emails never used for training (ADR 0008). |
| **The judge stays free** | It does not decide verdicts, so outages there cost nothing important. |
| **One container image for everything** | The same artifact runs locally and in CI. |
| **One shared history in Neon** | The monitor's runs and your runs in one place, visible in the dashboard. PR gate runs stay temporary. |
| **Encryption required for remote databases** | A database password and email texts travel over the internet. |
| **Every scanner run locally before adding it to CI** | So CI starts green and each finding is understood. |

---

## 10. Quality: how we know it works

| Indicator | End of Phase 7 | Now |
|---|---|---|
| Backend tests | 353 | **428** (+ 7 PostgreSQL tests that run in CI) |
| Code exercised by tests | 96% | **96%** |
| Backend code | about 5,500 lines | about 6,500 lines |
| Backend tests | about 3,150 lines | about 3,950 lines |
| Frontend | none | about 4,800 lines; 29 unit tests, 15 browser tests |
| CI on every change | 2 jobs | **6 jobs** (backend, postgres, frontend, e2e, container, security), plus CodeQL and the gate |

- All checks pass (verified on 3 December 2026): formatting, ruff, mypy strict, the layer
  rule, the workflow check, pytest.
- **Required checks:** no change reaches `main` without the gate and the CI jobs being green.
- **Verified in reality:** the gate blocked a bad prompt on GitHub; the monitor wrote to the
  shared database; the container ran hardened; every scanner was run; the README was followed
  in a fresh copy.
- **Bugs found by verification before users met them:** the key in error messages, the BOM,
  the invalid workflow, the Neon slowness, the image vulnerabilities, the time zone, the slow
  mock run.

---

## 11. What remains to do

### Your pending actions

| Action | Why |
|---|---|
| Record the demo video (`docs/demo.md`). | The script and the scenario are ready; the rehearsal costs about $0.0005. |
| Enable "Private vulnerability reporting" (Settings → Advanced Security). | `SECURITY.md` tells people to use it. |
| Check that `security` and `container` are required checks in the ruleset. | So a failing scan blocks merges too. |
| Review the open Dependabot pull requests. | Several propose **major** versions (Python 3.15, Node 25, PostgreSQL 19 images). Merge only if every check is green; majors deserve a closer look. |

### Possible improvements

- **Grow the golden dataset** from 24 to 60 cases or more. With 12 cases, 4 one-way regressions
  are needed for significance; more cases make the gate more sensitive.
- **Judge calibration set** (about 8 flawed summaries with expected scores, written by you),
  then `regguard judge calibrate`. Condition for making the judge gating.
- A **login** and a hosted dashboard, only if other people need access.
- **More applications** beyond the email classifier.

---

## 12. How to run it

From the `backend` folder, in PowerShell:

```powershell
$c = "..\examples\support-email-classifier\regguard.yaml"

# All quality checks (same as GitHub)
uv run python scripts/check.py

# Evaluate the production prompt against the baseline
uv run python -m regguard run -p v3 --baseline main --cases-from-baseline --report -c $c

# The dashboard (add --extra postgres when .env points to Neon)
uv run --extra postgres python -m regguard serve -c $c       # then http://127.0.0.1:8000

# What the PR gate would evaluate for a list of changed files
uv run python -m regguard ci plan --changed-files changed.txt --baseline main -c $c

# History and drift (shared database when .env points to Neon)
uv run --extra postgres python -m regguard history list
uv run --extra postgres python -m regguard drift -c $c

# Container (from the repository root)
docker compose up --build
```

Exit codes: **0** PASS or WARN, **1** invalid input, **2** configuration error, **3** provider
problem or ERROR verdict, **4** gate FAIL.

---

## 13. Appendix: pull request history

| PR | Date | Content |
|---|---|---|
| (direct) | 22 Nov | Phase 9: PR gate and daily monitor; progress report Phases 5 to 7 |
| (direct) | 22 Nov | Security fix: keys cleaned, never stored in errors, fatal errors stop the run |
| #1 | 24 Nov | Demo PR touching v2: blocked by the gate (closed, not merged) |
| #2 | 24 Nov | Outage switch and second pass |
| #3 | 26 Nov | Phase 8a: dashboard spike |
| #4 | 26 Nov | Phase 8b: web API |
| #5 | 26 Nov | Phase 8c: frontend skeleton |
| #6 | 26 Nov | Phase 8d: dashboard pages |
| #7 | 26 Nov | Phase 8e: speed, browser and accessibility tests; CI workflow fix |
| #8 | 26 Nov | Paid gate model: prompt v3, provider and cost tracking |
| #9 | 26 Nov | Baseline `main` moved to v3 |
| #10 | 30 Nov | Phase 10a: container image and compose |
| #11 | 3 Dec | Phase 10b: shared history in Neon |
| #12 | 3 Dec | Run source (manual, PR gate, monitor) |
| #13 | 3 Dec | Phase 10c: security scans, Dependabot, faster Neon |
| #14 | 3 Dec | Phase 10d: runbook and security policy |
| #15 | 3 Dec | Phase 11a: architecture documentation |
| #16 | 3 Dec | Phase 11b: README, license, screenshots, 2 fixes |
| #17 | 3 Dec | Phase 11c: demo scenario and script |

Dates are merge dates.
