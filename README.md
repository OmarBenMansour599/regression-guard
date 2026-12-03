# RegressionGuard

**CI for LLM behaviour: every prompt or model change is tested against a human-labelled dataset, compared with a pinned baseline, and blocked in the pull request if quality drops, with evidence.**

![The PR gate blocking a prompt change: 4 answers became unreadable, schema_valid fell from 100% to 66.7%](docs/images/pr-comment-fail.png)

*A real pull request: prompt v2 wrapped 4 answers in a JSON list. The gate found the 4 cases, measured the drop, and blocked the merge.*

## The problem

Changing a prompt, or getting a new model from your provider, can silently break an LLM feature. Unit tests don't catch it: the code did not change. A quick manual check on two or three examples doesn't catch it either: LLM answers vary from run to run, so you cannot tell a real regression from noise.

## The idea

Treat LLM behaviour like code. Its tests are a **golden dataset** written by people, and every change is compared with a **baseline**: a pinned, reviewed run.

1. **Run** the application (here, a support-email classifier) on every case.
2. **Score** each answer: valid format, correct category, a well-formed one-sentence summary, and summary quality graded by a second model.
3. **Compare** with the baseline case by case, with exact statistical tests, and give a verdict: **PASS**, **WARN**, **FAIL**, or **ERROR** when the provider failed and no quality verdict is possible.
4. **Enforce** it: a GitHub check blocks the pull request on FAIL or ERROR, a daily monitor detects **drift** (quality changing while the repository does not), and Slack alerts the team.

How the parts fit, with diagrams: [docs/architecture.md](docs/architecture.md).

## Quickstart (about 15 minutes, no API key)

You need **git**, **[uv](https://docs.astral.sh/uv/)** (it installs Python 3.12+ if needed) and, for the dashboard, **Node.js 24**. Windows, macOS and Linux all work.

**1. Install.**

```sh
git clone https://github.com/OmarBenMansour599/regression-guard.git
cd regression-guard/backend
uv sync
```

**2. Use the offline mock model.** It costs nothing and needs no key: it gives the same answer (`billing`) to every email.

```sh
export REGGUARD_LLM_PROVIDER=mock          # macOS, Linux, Git Bash
$env:REGGUARD_LLM_PROVIDER = "mock"        # Windows PowerShell
```

**3. Check the golden dataset.** 24 hand-written emails; the warning about 50 cases is expected.

```sh
uv run python -m regguard dataset validate -c ../examples/support-email-classifier/regguard.yaml
```

**4. Run the mock against the baseline.** The baseline `main` is a real run of the production prompt: 12 cases, 12 correct.

```sh
uv run python -m regguard run -p v3 --baseline main --cases-from-baseline --report -c ../examples/support-email-classifier/regguard.yaml
```

The mock answers `billing` to everything, so only 3 of the 12 emails are right. RegressionGuard says so, with evidence:

```text
Comparison: 20261203T005051Z-d8374f vs baseline 'main' (20261126T160759Z-f15f1a)
  FAIL  critical_regression      label_exact 100.0% -> 25.0% (-75.0 pts), 9 regressed / 0 improved of 12, p=0.002
  ...
  FAIL  critical_case_regressed  Critical case email-0007 regressed (now failing: label_exact)
  ...
VERDICT: FAIL
```

The command exits with code **4**, which is what makes CI fail. Open the HTML report it saved in `backend/reports/` to see each email, the expected answer and the mock's answer side by side.

**5. Open the dashboard.** Every run is recorded in a local SQLite history.

```sh
cd ../frontend
npm ci
npm run build
cd ../backend
uv run python -m regguard serve -c ../examples/support-email-classifier/regguard.yaml
```

Then open <http://127.0.0.1:8000>, go to **Runs**, click the mock's run, and click its **FAIL** verdict: the comparison with `main` opens, down to each changed email.

Nothing you just created is tracked by git (`.regguard/`, `runs/` and `reports/` are ignored). To start again, delete those three folders in `backend/`.

> **Windows:** always run tools as `python -m <tool>`, as above. With Smart App Control on, unsigned programs are blocked: the generated `.exe` launchers, and the Python builds that uv downloads. Install Python from python.org first; uv uses it ([ADR 0004](docs/adr/0004-python-version-and-smart-app-control.md)).

## Use it with a real model

1. Get an [OpenRouter](https://openrouter.ai) API key. Copy `.env.example` to `.env` at the repository root and set `REGGUARD_LLM_API_KEY`. `.env` is git-ignored: never commit a key.
2. Unset `REGGUARD_LLM_PROVIDER` (the default is the real, OpenAI-compatible provider), then run the same command as in step 4. The production prompt uses a paid model routed only to providers that keep no data; a 12-case run costs about **$0.0005** ([ADR 0008](docs/adr/0008-paid-gate-model.md)). The summary judge uses a free model: add `--no-judge` if its rate limit gets in the way.
3. Put it in CI: [docs/ci-setup.md](docs/ci-setup.md) sets up the PR gate and the daily monitor.
4. Your own application: add an app spec (its output schema and metrics) next to [apps/support_email.py](backend/src/regguard/apps/support_email.py) and register it in `apps/registry.py`, then write its prompts and label its dataset ([docs/labeling-guide.md](docs/labeling-guide.md)). [examples/support-email-classifier/](examples/support-email-classifier/) is the template for the files.

## What makes it different

- **Evidence, not just thresholds.** With a dozen cases, a 3-point drop is often noise. A regression must cross a threshold **and** be backed by evidence: an exact McNemar or sign test, or enough cases flipping the same way. The report also says when a dataset is too small to detect anything ([ADR 0003](docs/adr/0003-significance-aware-gating.md)).
- **An explicit baseline.** The reference is a pinned run, stored as a reviewable file and changed only on purpose, never "the previous run". Small regressions cannot add up unnoticed ([ADR 0002](docs/adr/0002-file-baselines-in-ci.md)).
- **Errors are not regressions.** A provider outage gives **ERROR**, never a false FAIL, and the gate fails closed. A hard cap on API calls (retries included), an outage switch and a second pass keep runs bounded and cheap.
- **Drift detection.** A daily run with an unchanged prompt catches the provider changing the model underneath you. The dashboard even shows which provider served each run.
- **Human ground truth.** Dataset labels are written by people, never generated by an LLM. The LLM judge stays informational until it has been calibrated against human scores.
- **Built like a product.** 427 backend tests, enforced code layers, strict typing, browser and accessibility tests, a hardened container, and security scans in CI ([SECURITY.md](SECURITY.md)).

## The dashboard

A local, read-only web app over the run history: runs, run details, comparisons, trends and drift, baselines and prompts. Light and dark mode.

![Compare page: FAIL verdict, reasons and metric deltas](docs/images/dashboard-compare.png)

![Changed cases in dark mode: email, reference answer and the unreadable candidate answer side by side](docs/images/dashboard-cases-dark.png)

It listens on `127.0.0.1` only and has no login, on purpose ([ADR 0009](docs/adr/0009-hosting.md)). More: [docs/dashboard.md](docs/dashboard.md).

## Documentation

[docs/README.md](docs/README.md) lists every document: architecture, CI setup, deployment (container image, Postgres), the runbook, and the 9 architecture decision records.

## Status

All planned phases are complete: evaluation engine, comparison and gating, history and drift, reports and Slack, the GitHub PR gate and daily monitor, the dashboard, and hosting (container image, shared history in Neon Postgres, security scans).

Known limits:
- The example dataset has 24 cases, so small regressions cannot reach significance. The reports say so; the fix is more labelled cases.
- The LLM judge is informational until it is calibrated.
- The dashboard is local only: there is no login.

## Tech stack

| Part | Tools |
|---|---|
| Engine and CLI | Python 3.12+ (3.14 locally), uv, Typer, Pydantic 2, httpx, SQLAlchemy 2 + Alembic |
| Quality | pytest, Ruff, mypy (strict), import-linter |
| History | SQLite locally, PostgreSQL (Neon) shared |
| Dashboard | FastAPI, Vite, React 19, TypeScript, Tailwind CSS 4, shadcn/ui, TanStack Query, Recharts, Playwright + axe |
| Delivery | GitHub Actions, Docker, Trivy, CodeQL, gitleaks, pip-audit, npm audit, Dependabot |
| LLMs | Any OpenAI-compatible API (OpenRouter by default) |

## License and author

[MIT](LICENSE). Built by Omar Ben Mansour ([@OmarBenMansour599](https://github.com/OmarBenMansour599)).
