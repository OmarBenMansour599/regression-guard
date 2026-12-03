# Architecture

RegressionGuard is **CI for LLM behaviour**:
1. It runs an LLM application (here, a customer-support email classifier) on a human-labelled golden dataset.
2. It compares the result with a pinned **baseline**, case by case.
3. It gives a verdict (PASS, WARN, FAIL or ERROR) that can block a pull request.
4. A daily monitor watches for **drift**: quality changing while the repository does not.

One Python package (a modular monolith, [ADR 0001](adr/0001-modular-monolith.md)) provides the CLI, the evaluation engine and a local dashboard. GitHub Actions run the same CLI. Every design decision has an ADR, listed [at the end](#decisions).

## 1. System context

```mermaid
flowchart LR
    dev([Developer]) -->|edits prompts, opens PRs| gh
    dev -->|regguard run / compare / serve| cli

    subgraph gh [GitHub]
        gate["PR gate<br/>evaluate.yml"]
        mon["Daily monitor<br/>monitor.yml"]
        ci["CI: tests, browser,<br/>container, security scans"]
    end

    subgraph rg [RegressionGuard]
        cli["CLI + engine<br/>(Python package)"]
        dash["Dashboard<br/>local, read-only"]
    end

    gate --> cli
    mon --> cli
    cli -->|"classifier: paid Gemma, bf16,<br/>no data collection"| orr[(OpenRouter)]
    cli -->|"judge: free model,<br/>non-gating"| orr
    cli -->|run history| neon[(Neon Postgres)]
    dash -->|reads| neon
    cli -->|"FAIL / ERROR / drift"| slack[(Slack)]
    gate -->|PR comment + required check| gh
```

What lives where:
| Where | What |
|---|---|
| **Git** (reviewed, versioned) | prompt versions, the golden dataset, `regguard.yaml` (thresholds), **baselines** ([ADR 0002](adr/0002-file-baselines-in-ci.md)) |
| **Files** (`backend/runs/`, `reports/`, `.regguard/cache/`) | each run's full result, HTML and Markdown reports, the answer cache |
| **History database** (Neon in practice, SQLite by default) | every recorded run and comparison, for trends, drift and the dashboard ([ADR 0005](adr/0005-history-and-drift.md)) |
| **Secrets** (`.env`, GitHub secrets) | the OpenRouter key, the database URL, the Slack webhook; never in git |

## 2. Code layers

Higher layers may import lower ones, never the reverse. `import-linter` enforces this on every check.

```mermaid
flowchart TB
    cli["cli<br/>commands, exit codes"] --> api["api<br/>FastAPI, read-only"]
    api --> services
    cli --> services["services<br/>use cases: run, compare, history,<br/>drift, report, notify, ci, dashboard"]
    services --> eval["evaluation<br/>executor, cache, runner, judge"]
    services --> comp["comparison<br/>diff, stats, verdict, drift"]
    services --> rep["reporting<br/>HTML, Markdown"]
    services --> notif["notifications<br/>Slack"]
    eval --> metrics["metrics<br/>scores, aggregates"]
    comp --> metrics
    metrics --> apps["apps<br/>app spec, output schema"]
    apps --> pds["prompts · datasets · storage"]
    pds --> providers["providers<br/>OpenAI-compatible HTTP, mock"]
    providers --> core["core<br/>types, settings, gating, errors"]
```

| Package | Role |
|---|---|
| `core` | Shared types (`RunResult`, `Comparison`…), settings from `REGGUARD_*`, gate thresholds, errors. **No I/O.** |
| `providers` | One HTTP attempt per call to any OpenAI-compatible API (OpenRouter), plus a mock. Records the provider that answered and the cost. Never stores the API key in errors. |
| `prompts`, `datasets` | Versioned prompt files with a behaviour fingerprint, and the golden dataset with validation, personal-data checks and stratified selection. |
| `storage` | Run files, baseline files, the history database (SQLAlchemy 2, Alembic migrations shipped in the package). |
| `apps` | What an application is: its inputs and output schema (the email classifier today). |
| `metrics` | Scores per case (`schema_valid`, `label_exact`, `summary_format`, similarity, judge) and run aggregates (pass rate, per-category recall, F1, latency, tokens). **No I/O.** |
| `evaluation` | The **only place with retry policy**: concurrency limit, rate limiter, call budget (retries included), backoff, outage switch, second pass, cache. |
| `comparison` | Case pairing, the exact McNemar / sign test, thresholds, the verdict, drift. **Pure and deterministic.** |
| `reporting`, `notifications` | HTML report and PR Markdown (escaped, no email text in Markdown); Slack Block Kit messages. |
| `services` | Use cases that tie the layers together; what both the CLI and the API call. |
| `api`, `cli` | Thin shells: parse input, call services, format output. |

## 3. One evaluation run

```mermaid
sequenceDiagram
    actor U as You / CI
    participant CLI as cli
    participant RS as run_service
    participant EX as executor
    participant P as OpenRouter
    participant RN as runner + metrics
    participant ST as files + history DB
    participant CMP as comparison

    U->>CLI: regguard run -p v3 --baseline main
    CLI->>RS: prepare (prompt, dataset, cases, budget)
    RS-->>CLI: plan: 12 calls, N cached, cap 30
    loop each case (max 3 at a time, rate-limited)
        RN->>EX: request
        alt in cache
            EX-->>RN: cached answer (free)
        else
            EX->>P: one HTTP attempt
            P-->>EX: answer, provider, cost (or 5xx / 429)
            Note over EX: retries with backoff, hard budget,<br/>outage switch after 3 failures,<br/>second pass after 60 s
        end
        RN->>RN: parse JSON, score metrics (+ optional judge)
    end
    RN-->>RS: RunResult (COMPLETED, or ERROR if >10% technical failures)
    RS->>ST: runs/<id>/result.json + history row
    CLI->>CMP: compare with baseline main
    CMP-->>CLI: PASS / WARN / FAIL / ERROR + reasons
    CLI->>ST: comparison file + history row
    CLI-->>U: report, Slack (opt-in), exit code 0 / 3 / 4
```

Two rules hold throughout:
- **A technical failure is never a quality regression.** Too many failed calls make the run **ERROR**, not FAIL.
- **Cost is bounded.** `--max-requests` is a hard cap on real API calls, retries included. Answers already received are cached, so re-running costs only what is missing.

## 4. How a verdict is decided

```mermaid
flowchart TB
    start([Candidate run vs baseline]) --> err{Candidate run<br/>in ERROR?}
    err -->|yes| E["ERROR<br/>no quality verdict, exit 3"]
    err -->|no| hard{"Hard rule broken?<br/>valid format below 95%<br/>or a critical case regressed"}
    hard -->|yes| F["FAIL, exit 4"]
    hard -->|no| m["For each gating metric:<br/>change vs warn / critical threshold"]
    m --> ev{"Evidence?<br/>p below 0.10 (McNemar / sign test)<br/>or at least 3 cases regressed"}
    ev -->|critical + evidence| F
    ev -->|warn + evidence| W["WARN, exit 0<br/>(4 with --fail-on-warn)"]
    ev -->|no evidence| P["PASS, exit 0"]
```

On a small dataset, one case is several percentage points, so a fixed threshold alone fires on noise. A drop must be both **large** and **unlikely to be chance** ([ADR 0003](adr/0003-significance-aware-gating.md)). Cases are **paired**: only cases that changed between the two runs count as evidence. Informational metrics (judge score, similarity, latency) are shown but never decide.

## 5. The PR gate

```mermaid
flowchart LR
    pr([Pull request]) --> diff[git diff]
    diff --> plan["regguard ci plan"]
    plan -->|nothing relevant| green["green check<br/>nothing to evaluate"]
    plan -->|"dataset changed<br/>without new baseline"| blocked["red check, blocked"]
    plan -->|changed prompt versions| run["regguard run each prompt<br/>on the baseline's cases"]
    run --> sum["regguard ci summarize<br/>FAIL > ERROR > WARN > PASS"]
    sum --> comment["one PR comment,<br/>updated on each push"]
    sum --> check["required check<br/>red on FAIL or ERROR"]
```

- **Fail closed:** an ERROR (provider outage, budget) blocks too, and the comment says to re-run.
- PR runs are throwaway: they are not recorded in the history.
- Fork PRs get no secrets, so they cannot be evaluated, and they fail closed.

See [ADR 0006](adr/0006-ci-gate.md) and [docs/ci-setup.md](ci-setup.md).

## 6. Monitoring and drift

Every day at 06:17 UTC, `monitor.yml` re-runs the **baseline's prompt** with fresh calls (no cache) and records the run in Neon. Then `regguard drift` looks at the history:
- **only comparable runs** count: same prompt fingerprint, model, dataset, cases and judge;
- **only fresh runs** count, since cached answers cannot drift;
- a metric **drifts** when its 7-run moving average is worse than the baseline by the warn threshold **and** the last 3 runs are all worse;
- with fewer than 3 such runs the answer is **INSUFFICIENT**, never a falsely reassuring "OK";
- Slack is told **once per drift episode**, not every day.

Each run records **which provider answered**. If drift starts when the provider changed, the run page shows it. See [ADR 0005](adr/0005-history-and-drift.md) and [ADR 0008](adr/0008-paid-gate-model.md).

## 7. History data model

```mermaid
erDiagram
    eval_run ||--o{ run_metric : has
    eval_run ||--o{ case_result : has
    eval_run ||--o{ comparison : "is candidate of"
    eval_run {
        string run_id PK
        string app
        string prompt_version
        string prompt_hash
        string dataset_hash
        string model
        string trigger "manual, ci, schedule"
        string status "completed, error"
        datetime started_at
        int api_calls
        int cache_hits
        text result_json "full RunResult"
    }
    run_metric {
        string run_id FK
        string name "pass_rate, label_exact/billing..."
        float value
        int n
    }
    case_result {
        string run_id FK
        string case_id
        int sample_idx
        bool passed
        string error_type
        int judge_score
    }
    comparison {
        string candidate_run_id FK
        string baseline_run_id
        string baseline_name
        string verdict
        text comparison_json
    }
```

- Prompts and datasets are **not** copied into the database: git already versions them, and a second copy could disagree.
- `result_json` lets the database rebuild any run on its own. Lists never load it; it costs about 30 KB per run.
- Migrations ship inside the package (`regguard db upgrade`). A test checks that migrations and models describe the same schema, on SQLite and on PostgreSQL in CI.

**Remote database rules:**
- TLS required (`sslmode=require`; weaker modes refused);
- 10-second connection timeout;
- one pooled engine per process;
- autocommit reads and transactional writes.

From 3 to 6 s per dashboard request down to 0.1 to 0.6 s against us-east-1 ([ADR 0009](adr/0009-hosting.md)).

## 8. The dashboard

```mermaid
flowchart LR
    browser["Your browser<br/>127.0.0.1:8000"] -->|"GET only, Host checked"| fastapi["FastAPI<br/>regguard serve"]
    fastapi -->|"/assets, index.html"| spa["React app (built by Vite)<br/>gzip, immutable cache"]
    fastapi -->|"/api/*"| svc["dashboard_service<br/>(read-only)"]
    svc --> hist[(history DB)]
    svc --> files["prompts, dataset,<br/>baselines (git)"]
```

- **One process, local only, read-only:**
  - it listens on `127.0.0.1` and refuses other `Host` names (DNS rebinding);
  - it has no write route and no CORS;
  - it sets a strict Content-Security-Policy.

  Promoting a baseline or starting a run stays in the CLI, so it goes through a reviewed PR.
- **Types generated from the API's OpenAPI description:** CI fails when the frontend is out of date.
- **Quality gates in CI:**
  - type check, lint, unit tests;
  - a real browser opening every page in light and dark mode, with no console errors;
  - an axe accessibility audit (WCAG 2 A/AA).

See [ADR 0007](adr/0007-dashboard-stack.md) and [docs/dashboard.md](dashboard.md).

## 9. Delivery and supply chain

| Job / tool | Checks |
|---|---|
| `backend` (Python 3.12 and 3.14) | ruff, ruff format, mypy strict, layer contract, workflow-file check, pytest (~425 tests) |
| `postgres` | migrations and repository on a real PostgreSQL 16 |
| `frontend` | API types current, type check, lint, Vitest, build |
| `e2e` | every page in Chromium (light and dark), console errors, axe audit |
| `container` | image builds, is healthy, serves, refuses foreign hosts, runs as non-root, has no `.env` or build tools; Trivy (fixable HIGH/CRITICAL fail) |
| `security` | pip-audit, npm audit, gitleaks (whole history) |
| CodeQL | Python, TypeScript and the workflow files themselves |
| Dependabot | weekly grouped updates for actions, Python, npm and Docker |
| RegressionGuard gate | the product itself, on every PR that touches a prompt, dataset, baseline or config |

The container image is two-stage (Node builds, Python 3.14 slim runs). It is pinned by digest, runs as non-root, has no pip or build tools, and weighs 305 MB. See [docs/deployment.md](deployment.md).

## Decisions

| ADR | Decision |
|---|---|
| [0001](adr/0001-modular-monolith.md) | One well-layered Python package, not services |
| [0002](adr/0002-file-baselines-in-ci.md) | Baselines are files in git, changed only through the CLI and reviewed in PRs |
| [0003](adr/0003-significance-aware-gating.md) | Fail only on a large drop **with** statistical evidence |
| [0004](adr/0004-python-version-and-smart-app-control.md) | Python 3.14 locally under Windows Smart App Control; tools run via `python -m` |
| [0005](adr/0005-history-and-drift.md) | History database (4 tables) and drift over comparable fresh runs |
| [0006](adr/0006-ci-gate.md) | The PR gate and daily monitor in GitHub Actions; fail closed |
| [0007](adr/0007-dashboard-stack.md) | Vite + React dashboard served by FastAPI; local and read-only |
| [0008](adr/0008-paid-gate-model.md) | Paid model for the gate, pinned to bf16 providers that do not train on the data |
| [0009](adr/0009-hosting.md) | One container image, hosted history in Neon, local dashboard, supply-chain scans |
