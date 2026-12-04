# Documentation

Start with **[architecture.md](architecture.md)**: what RegressionGuard does and how the parts fit, with diagrams.

## Use it

| Document | Read it when you want to |
|---|---|
| [labeling-guide.md](labeling-guide.md) | write or review golden-dataset cases |
| [ci-setup.md](ci-setup.md) | set up the PR gate and the daily monitor on GitHub, or change the dataset or the baseline |
| [dashboard.md](dashboard.md) | run, develop or test the local dashboard |
| [deployment.md](deployment.md) | run the container image, the compose stack, or the shared history on Neon |
| [slack-setup.md](slack-setup.md) | receive FAIL, ERROR and drift alerts in Slack |
| [runbook.md](runbook.md) | fix something that went wrong (symptom → meaning → action) |
| [demo.md](demo.md) | record the 3-minute demo: a real PR blocked by the gate, step by step |
| [../SECURITY.md](../SECURITY.md) | report a vulnerability, or see what the project protects and how |

## Understand the decisions

| ADR | Decision |
|---|---|
| [0001](adr/0001-modular-monolith.md) | One Python package with enforced layers, no services |
| [0002](adr/0002-file-baselines-in-ci.md) | Baselines are JSON files in the repository, changed only through the CLI |
| [0003](adr/0003-significance-aware-gating.md) | A regression needs evidence (exact tests, case counts), not only a threshold |
| [0004](adr/0004-python-version-and-smart-app-control.md) | Python 3.14 locally under Windows Smart App Control |
| [0005](adr/0005-history-and-drift.md) | Run history in a database, drift over fresh comparable runs |
| [0006](adr/0006-ci-gate.md) | The PR gate (fails closed) and the daily monitor in GitHub Actions |
| [0007](adr/0007-dashboard-stack.md) | Dashboard stack: Vite + React served by FastAPI |
| [0008](adr/0008-paid-gate-model.md) | A paid gate model pinned to providers that do not keep data |
| [0009](adr/0009-hosting.md) | One container image, a hosted history, a local dashboard |

## History

- [technical-plan.md](technical-plan.md): the plan written before any code. Its opening note lists what later changed.
- [report/project-summary.md](report/project-summary.md): the whole project in a few pages (also as PDF).
- [report/](report/): progress reports, phase by phase (Markdown, LaTeX and PDF).
