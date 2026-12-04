# RegressionGuard: Project Summary (Phases 0 to 11)

**Project:** Model Regression Detection System ("RegressionGuard")
**Author:** Omar Ben Mansour
**Period:** 9 November to 4 December 2026
**Status:** complete and in use: the gate protects every pull request, a daily job watches
for drift. Details: the three progress reports in `docs/report/`.

---

## 1. In one paragraph

RegressionGuard is **continuous integration for LLM behaviour**. An application built on a
large language model is controlled by a prompt and a model choice. Changing either, or the
provider quietly changing the model, can make it worse while every ordinary test still passes.
RegressionGuard runs the application on a **golden dataset** written by people, scores every
answer, compares the result case by case with a pinned **baseline**, and gives a verdict:
**PASS, WARN, FAIL**, or **ERROR** when the provider failed. In GitHub, a FAIL or ERROR blocks
the pull request. A daily job detects **drift**, Slack alerts the team, and a local dashboard
shows everything. The example application classifies customer-support emails into 4 categories
and summarises them in one sentence.

---

## 2. Why the problem is hard

| Difficulty | What RegressionGuard does about it |
|---|---|
| **LLM answers vary.** On a small dataset, two or three answers flip from one run to the next with no change at all. Fixed thresholds ("fail at −3%") would raise constant false alarms. | A drop must cross a threshold **and** be backed by evidence: an exact statistical test on the cases that changed, or at least 3 cases breaking the same way. |
| **Averages hide breakage.** A prompt can keep 100% accuracy on the answers it formats correctly while making a third of its answers unreadable by the program that uses them. | Each case is checked on several dimensions (format, category, summary rules), and compared with the same case in the baseline. Hard rules (95% format floor, critical cases) apply whatever the statistics. |
| **The model can change behind the same name.** | A daily run with the prompt unchanged, fresh answers only, and a drift rule (7-run average and 3 bad runs in a row) that alerts once per episode. |
| **Providers fail.** Outages, rate limits, malformed keys. | Failures are **ERROR**, never a false FAIL. The gate fails closed. A hard cap on API calls (retries included), an outage switch and a second pass keep runs bounded and cheap. |
| **Grading summaries is subjective.** | Deterministic checks gate; a second model grades meaning from 1 to 5 but stays informational until calibrated against human grades. |

---

## 3. How it works

```
  pull request changes a prompt
        |
        v
  ci plan --> run on the real model (12 cases, cache, call cap)
                     |
                     v
              score each answer --> compare with baseline "main", case by case
                                            |
                                            v
  PR comment <----------------- verdict PASS / WARN / FAIL / ERROR
        |
        v
  required check: merge allowed or blocked

  every day: fresh run --> history database (Neon) --> drift --> Slack
                                    |
                                    v
                          local dashboard (read-only)
```

One Python package (a "modular monolith" with layers checked automatically) provides the
command-line tool, the evaluation engine, the comparison logic and the dashboard's API.
GitHub Actions runs the same commands as a developer does.

---

## 4. Timeline

| Phase | Dates | What it delivered |
|---|---|---|
| **0** Planning | 9 Nov | Technical plan, three founding decisions (modular monolith, file baselines, evidence-based gating). |
| **1** Foundation | 9 to 10 Nov | Project setup, settings and secrets from environment variables only, automatic checks in CI. |
| **2** AI and prompts | 10 Nov | Provider for any OpenAI-compatible service, offline mock, versioned prompts with fingerprints. |
| **3** Golden dataset | 10 to 12 Nov | Case format, validation with personal-data checks, labelling guide, 24 hand-written emails. |
| **4** Evaluation engine | 12 Nov | Reliable calls (rate limits, retries, cache, budget), metrics, traceable result files. |
| **5** Comparison and judge | 12 to 18 Nov | Baselines, case-by-case comparison, statistical evidence, verdicts; summary metrics; an AI judge, improved until it agreed with a human on 12 of 12. |
| **6** History and drift | 18 to 20 Nov | History database (SQLite, PostgreSQL), drift detection, hard cap on API calls. |
| **7** Reports and alerts | 20 Nov | HTML report, Markdown summary, Slack notifications, all escaped and free of personal data. |
| **9** GitHub gate | 22 to 24 Nov | Gate on every pull request, daily monitor; outage switch. Verified on GitHub: a bad prompt was blocked. |
| **8** Dashboard | 25 to 26 Nov | Web dashboard (6 pages), read-only and local; browser and accessibility tests. |
| Gate model | 26 to 27 Nov | Paid, pinned model for the gate: reliable, about $0.0005 a run, no data collection. |
| **10** Hosting | 27 Nov to 3 Dec | Hardened container image, shared history in Neon, security scans, runbook, security policy. |
| **11** Documentation | 3 to 4 Dec | Architecture with diagrams, README with a quickstart that needs no key, MIT license, demo script, these reports. |

Phase 9 came before Phase 8 on purpose: the automatic gate is the core value, the dashboard a
convenience.

---

## 5. Proven on real data

| Evidence | Result |
|---|---|
| **The regression demo.** A shorter prompt (`v2`) versus the production prompt. | **FAIL**, locally (12 Nov) and on GitHub (24 Nov), with the same 4 emails both times: the model wrapped its answer in a list, so format validity fell from 100% to 66.7% (p = 0.062, below the 95% floor). Accuracy on readable answers stayed at 100%: exactly the silent breakage averages hide. The tempting side: 66% fewer tokens. |
| **The merge was blocked.** | Required check red, comment posted, merge button disabled. |
| **Provider outages** (20, 22 and 24 Nov). | Every one reported as **ERROR**, never as a regression. They led to the call cap, the outage switch, and the paid gate model. |
| **The paid gate model.** | 12 of 12 correct, 0 retries, median latency 0.9 s, $0.00071 for a run. |
| **The AI judge.** | After one improvement (personal data caps the score), it agreed with a human reading on 12 of 12 summaries. |
| **The shared history.** | The monitor's run on GitHub appeared in the local dashboard through Neon. |
| **The README.** | Followed word for word in a fresh copy, with no API key: it works as written. |

---

## 6. Key decisions

Nine decisions are recorded as ADRs in `docs/adr/`. The ones that shaped the project most:

| Decision | Why |
|---|---|
| **Evidence before alarm** (ADR 0003) | A gate that cries wolf gets ignored. Thresholds alone are noise on small datasets. |
| **An explicit, pinned baseline** (ADR 0002) | Comparing with "the previous run" lets small drops add up unnoticed. The baseline changes only on purpose, through a reviewed pull request. |
| **ERROR is not FAIL** | An outage must never look like "your prompt got worse", and must never let a change through either. |
| **Human-written ground truth** | An answer key written by an AI would test the AI against itself. |
| **CLI first; the dashboard is read-only and local** (ADR 0001, 0007, 0009) | CI needs no server. The dashboard shows email text, so it never leaves the PC; changing a baseline stays a deliberate act. |
| **A paid model pinned to one precision, with no data collection** (ADR 0008) | Reliable and reproducible gate results; emails never used for training. |
| **Security by default** | Secrets only in environment variables and GitHub secrets, never printed; encrypted database connections; pinned dependencies; scans on every change. |

---

## 7. In numbers

| Measure | Value |
|---|---|
| Backend code / tests | about 6,500 / 3,950 lines of Python |
| Automated tests | 428 backend (96% of the code exercised), 29 frontend, 15 browser tests |
| CI jobs on every change | 6 (backend, PostgreSQL, frontend, browser, container, security), plus CodeQL and the gate |
| Commits / merged pull requests | 50 / 16 |
| Architecture decisions recorded | 9 |
| Cost of one gate run | about $0.0005 |
| Golden dataset | 24 hand-written emails (12 used by the gate) |

---

## 8. Lessons learned

1. **Verify in reality, not only in tests.** Almost every serious bug was found by running the
   real thing: the API key quoted inside an error message, an invalid workflow that silently
   stopped all checks, a database 3 to 6 seconds away per request, a dashboard one hour off.
   Unit tests built from Python objects could not have caught them.
2. **Measure before optimising.** The dashboard was fast locally; only measuring it against the
   real remote database showed the problem and its cause (a new encrypted connection per
   request).
3. **Small datasets need honest statistics.** With 12 cases, one case is 8.3 points. The
   reports say how many regressions would be needed to reach significance, rather than
   pretending to precision.
4. **Free tiers are fine for development, not for a gate.** Three outages in five days made
   the gate unreliable; $10 of credits (valid for a year) pays for thousands of gate runs.
5. **Error messages are data too.** Anything stored or published (results, reports, PR
   comments, Slack) must be checked for secrets and personal data.
6. **The environment shapes the design.** Windows Smart App Control blocks unsigned programs,
   which ruled out several heavy libraries and led to `python -m` everywhere, spikes before
   each new tool, and npm without install scripts.

---

## 9. Limits and next steps

- **Dataset size.** 24 cases is a start: small regressions cannot reach significance. Growing
  it to 60 or more hand-labelled emails is the most valuable next step.
- **The judge is informational** until a human-written calibration set shows it gives low
  scores when it should.
- **The dashboard has no login**, on purpose. Sharing it would need authentication, HTTPS and
  a host.
- **One example application.** The engine is generic (an app spec declares the answer shape
  and metrics), but only the email classifier exists so far.

---

## 10. Where to find more

| For | Read |
|---|---|
| Using it in 15 minutes | `README.md` |
| How it is built | `docs/architecture.md` |
| Why it is built that way | `docs/adr/` |
| Every phase in detail | `docs/report/progress-report.md` (0 to 4), `progress-report-phases-5-7.md`, `progress-report-phases-8-10.md` |
| Operating it | `docs/ci-setup.md`, `docs/deployment.md`, `docs/runbook.md` |
| The demo | `docs/demo.md` |
