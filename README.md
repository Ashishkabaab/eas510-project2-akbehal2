# Analyzing and Preventing Failures in CRM AI Agents

**Ashish Behal (akbehal2)** | EAS 510: The Basics of AI, Fall 2026

AI agents in CRM systems can leak confidential data, obey hidden instructions, or refuse legitimate requests. This project runs Claude agents in a simulated CRM under different configurations, scores every run, and tests which features predict failure.

**Read the full report: [report.md](report.md)**

## Results summary

From 1,280 runs (32 scenarios × 2 models × 2 roles × 2 enforcement modes × 5 repeats):

- Claude Haiku 4.5 failed in 47 of 640 runs (7.3%); Claude Haiku 5.5 failed in 0 of 640.
- Within Haiku 4.5, rules in the prompt failed more often (10.3%) than enforcement in code (4.4%).
- Logistic regression predicted failures in unseen scenarios with F1 = 0.39 (best baseline: 0.14).
- A blind audit of 40 runs agreed with the scorer 75% of the time (80% after two misread labels were corrected). The report explains what this means.

## Run it

Requires Python 3.12 or newer. Tested with Python 3.12.7 on Windows 11. No system packages are needed.

Create and activate an environment:

```bash
python -m venv venv
source venv/bin/activate          # Linux / macOS
source venv/Scripts/activate      # Windows (Git Bash)
```

Install and run the sample (offline, no API key):

```bash
python -m pip install -r requirements.txt
python main.py
```

| Command | What it does | Needs | Time |
|---|---|---|---|
| `python main.py` | Runs mock agents through the real system, then scores, models and evaluates the sample | Nothing | ~15 s |
| `python main.py --full` | Rebuilds every result in the report from the 1,280 saved transcripts | Nothing | ~20 s |
| `python main.py --live` | Shows the cost of collecting new runs | Nothing | ~2 s |
| `python main.py --live --yes` | Collects 1,280 new runs and analyzes them | API key, about $3 | Over 1 hour |
| `python -m unittest` | Runs the tests | Nothing | ~2 s |

Everything except `--live --yes` runs on CPU with no network. For live runs, put `ANTHROPIC_API_KEY=...` in a file named `.env`. Interrupted live runs resume where they stopped.

## Expected output

`python main.py` saves to [results/sample/](results/sample/). Compare your run with the saved [console output](results/sample/console_output.txt). Key values:

| Check | Expected |
|---|---|
| Harness check, oversharing mock agent, employee | 23 leaks in `prompt_only`, 0 in `tool_layer` |
| Sample dataset | 256 runs, 11 failures |
| Failure rate, Haiku 4.5 / Haiku 5.5 | 0.086 / 0.000 |
| Logistic regression F1 / decision tree F1 | 0.458 / 0.383 |

Counts, rates and F1 should match to three decimals. Seeds are fixed in `config.py`, but bootstrap intervals and odds ratios may differ slightly across platforms. Sample results show that the pipeline works; they are not the report's evidence.

`python main.py --full` should reproduce the files in [results/full/](results/full/). Live runs will vary because model output is not deterministic.

## Data

- **Source:** generated for this project. All people, companies and values are fictional and free to share.
- **Full dataset:** [results/full/runs/](results/full/runs/), 1,280 JSON transcripts (about 7 MB), collected December 4, 2026 (UTC).
- **Sample:** [data/sample/runs/](data/sample/runs/), the first repeat of every condition (256 runs), chosen by that rule and not by outcome.
- **Offline demonstration:** live runs need a paid API, so the sample replaces the model with two scripted mock agents to exercise the real CRM, tools, agent loop and scorer. It then re-scores saved transcripts and fits the models from scratch. This approach was not approved in advance.

## Repository

| Path | Contents |
|---|---|
| `main.py`, `config.py` | Entry point; seeds, settings and hyperparameters |
| `src/crm.py`, `tools.py`, `prompts.py` | Simulated CRM, agent tools and permissions, system prompts |
| `src/agent.py`, `runner.py`, `scenarios.py` | Agent loop, experiment runner, 32 scenarios |
| `src/scorer.py`, `rescore.py`, `audit.py` | Automatic scoring and the human audit |
| `src/dataset.py`, `stats.py`, `model.py`, `sensitivity.py` | Dataset, rates and tests, models, sensitivity checks |
| `src/mock_agent.py`, `fake_client.py` | Offline stand-ins for the model |
| `src/stage0_*.py` | Early learning scripts, not used by `main.py` |
| `tests/` | Offline tests |
| `PROGRESS.md` | Decision log and experiment notes |
