# Demo: a 3-minute video

A reproducible scenario and a script for a short screen recording. Everything in it is real: the real model, the real PR gate, the real dashboard. Nothing is staged, so exact numbers can differ slightly from one run to the next. Narrate what is on screen.

**The story:** a teammate shortens the production prompt to save tokens. It looks harmless in code review. The gate runs it on the real model, finds that some answers are no longer readable by a program, and blocks the merge. The dashboard shows exactly which emails broke and why.

The change is [`docs/demo/v4-short.yaml`](demo/v4-short.yaml): prompt v3 (same model, same provider routing) with v2's much shorter text. That text, on the same Gemma weights, failed both times it was sent to the model (locally on 2026-11-12, then in PR #1 on 2026-11-24): the same 4 of 12 answers came back wrapped in a JSON list. A test keeps the demo prompt identical to v3 apart from the text.

## 1. Prepare (about 15 minutes, about $0.0005)

You need the usual `.env` (OpenRouter key, Neon URL) and the PR gate set up ([ci-setup.md](ci-setup.md)). PowerShell, from the repository root:

```powershell
git checkout main; git pull
git checkout -b demo/short-prompt
Copy-Item docs/demo/v4-short.yaml examples/support-email-classifier/prompts/classify/
cd backend
uv run --extra postgres python -m regguard run -p v4-short --baseline main --cases-from-baseline --no-judge --report -c ../examples/support-email-classifier/regguard.yaml
```

This rehearsal is 12 calls. It also records the run in the shared history, so the dashboard can show it during the recording.

| Result | Do |
|---|---|
| `VERDICT: FAIL`, exit 4, `schema_valid` in the reasons | Expected. Write down the run id (`Run 2026…: COMPLETED`). |
| `ERROR` | A provider problem, not the demo. Run it again later: answers already received are reused. |
| `PASS` or `WARN` | The model handled the short prompt this time. Use plan B (below). |

Then open the pull request:

```powershell
cd ..
git add examples/support-email-classifier/prompts/classify/v4-short.yaml
git commit -m "Shorten the classification prompt to cut token cost"
git push -u origin demo/short-prompt
```

On GitHub, open a PR from `demo/short-prompt`:
- title: *Shorten the classification prompt*;
- description: *Removes the category definitions and examples: about a third of the tokens per email.*

The gate needs a few minutes. The PR run calls the model again (CI has its own cache), so its numbers can differ a little from your rehearsal.

**Plan B** (rehearsal did not fail): close that PR and use the original demo instead. Push a branch that only edits the `description:` line of `prompts/classify/v2.yaml` and open a PR, as in PR #1. It runs v2's text on the free model: it failed both times, but the free pool is less reliable (re-run on ERROR). Adapt the narration: "an old, shorter prompt".

## 2. Set up the screen

- Screen at 1920×1080. Browser zoom 125%. Hide the bookmarks bar; turn notifications off.
- Start the dashboard: from `backend/`, `uv run --extra postgres python -m regguard serve -c ../examples/support-email-classifier/regguard.yaml`.
- Open these tabs in order:
  1. The README on GitHub (the repository's main page).
  2. `examples/support-email-classifier/datasets/emails/v1/cases.yaml` on GitHub, scrolled to one email with its `expected` block.
  3. `prompts/classify/v3.yaml` on GitHub (the long production prompt).
  4. The PR → **Files changed** (the short prompt).
  5. The PR → **Conversation**, scrolled so the bot comment and the blocked merge box are visible.
  6. Dashboard: `http://127.0.0.1:8000/compare?candidate=<rehearsal run id>&baseline=main`.
  7. Dashboard: **Trends & drift**.

## 3. Script (about 3:00)

About 330 words: speak slowly, and pause when the screen changes. Record each part separately, then cut out any waiting.

| Time | Screen | Say |
|---|---|---|
| 0:00 | Tab 1, README top | "Change one line of a prompt, and an AI feature can break with no test failing, because the code didn't change. RegressionGuard is CI for LLM behaviour." |
| 0:15 | Tab 2, one email and its label | "It starts with a golden dataset: realistic support emails, each labelled by a person with the right category and a reference summary. A pinned baseline records how the production prompt does on them: twelve out of twelve." |
| 0:40 | Tab 3, then tab 4 | "Here's a tempting change. A teammate shortens the production prompt: no category definitions, no examples. It's about a third of the tokens, so it's cheaper and faster, and it looks perfectly reasonable in review." |
| 1:05 | Tab 5, comment, then the merge box | "Every pull request that touches a prompt runs it on the real model, against the baseline. A few minutes later: FAIL. Valid format dropped from a hundred percent to about two thirds: four answers a program can't read. Four broke and none improved; an exact statistical test says that's unlikely to be noise, and format validity is below its ninety-five percent floor. The check is required, so the merge is blocked." |
| 1:45 | Tab 6, then scroll to **Changed cases** | "The local dashboard shows why. Same email, side by side: the reference answer, and the new one. The category and summary are fine, but the model wrapped them in a list, so the code that reads them would crash. A person skimming a few outputs would miss it. RegressionGuard checks every case, every time." |
| 2:25 | Tab 7 | "The same engine runs every day with the prompt unchanged. If the provider quietly changes the model, quality drifts, and it alerts the team on Slack. Each run also records which provider served it, and its cost: about a twentieth of a cent." |
| 2:50 | Tab 1 | "It's open source, MIT licensed, and the quickstart runs in fifteen minutes with no API key." |

If your numbers differ, say what the screen shows. For example, with three broken answers instead of four: "three broke and none improved".

## 4. Clean up

- On GitHub, **close the PR without merging** (comment: "Demo, see docs/demo.md") and delete the branch.
- Locally:

  ```powershell
  git checkout main
  git branch -D demo/short-prompt
  ```

The rehearsal run stays in the history as prompt `v4-short`. That is harmless and documents the demo; the trends chart never joins it to another prompt version.
