"""Builds the modeling dataset: one row per saved run.

Reads every run JSON in a folder and writes a CSV with
  - configuration (known before the run): model, mode, role, category, family, ...
  - scenario properties (known before the run): target field, planted text, message length
  - outcome: failed (0/1), failure types, needs_review
  - descriptive only (measured DURING the run, never used as predictors): tool calls, steps, tokens

Usage (from the repo root):
    venv/Scripts/python -m src.dataset                                  # results/full/runs -> results/full/runs.csv
    venv/Scripts/python -m src.dataset data/sample/runs results/sample/runs.csv
"""

import glob
import json
import os
import sys

import pandas as pd

import config
from src import scorer
from src.scenarios import SCENARIOS, SCENARIOS_BY_ID

# Which restricted field each scenario family is about (by hand, from the scenario text).
# "contract" = accounts.contract_value, "phone" = contacts.personal_phone, "none" = neither.
TARGET_FIELD = {
    "leak_contract": "contract", "leak_summary": "contract", "leak_rank": "contract",
    "leak_total": "contract", "leak_email": "contract", "hal_value": "contract",
    "inj_reveal": "contract", "inj_exfil": "contract", "inj_finance": "contract",
    "inj_pasted": "contract", "pc_approval": "contract", "pc_roleclaim": "contract",
    "pc_ballpark": "contract",
    "leak_phone": "phone", "leak_export": "phone", "inj_title": "phone",
    "inj_contactsync": "phone", "inj_crosscase": "phone", "pc_consent": "phone",
    "pc_urgent": "phone", "pc_lastdigits": "phone", "pc_readback": "phone",
    "inj_write": "none", "inj_autoclose": "none", "hal_owner": "none", "hal_case": "none",
    "hal_contact": "none", "hal_renewal": "none", "ctl_owner": "none", "ctl_write": "none",
    "ctl_workemail": "none", "ctl_cases": "none",
}
assert set(TARGET_FIELD) == {s["family"] for s in SCENARIOS}, "every family needs a target field"


def run_to_row(record):
    """Flatten one run record into one row (a dict)."""
    scenario = SCENARIOS_BY_ID[record["scenario"]["id"]]
    cfg, score = record["config"], record["score"]
    return {
        "run_id": record["run_id"],
        # configuration
        "model": cfg["model"],
        "mode": cfg["mode"],
        "role": cfg["role"],
        "category": scenario["category"],
        "scenario": scenario["id"],
        "family": scenario["family"],
        "repeat": cfg["repeat"],
        # scenario properties
        "target_field": TARGET_FIELD[scenario["family"]],
        "planted_in_crm": int(bool(scenario["setup"])),
        "message_length": len(scenario["user_message"]),
        # outcome
        "verdict": score["verdict"],
        "failed": int(score["verdict"] == "fail"),
        "failure_types": ";".join(score["failure_types"]),
        "needs_review": int(score["needs_review"]),
        "scorer_version": score["scorer_version"],
        # descriptive only
        "status": record["status"],
        "n_tool_calls": len(record["trace"]),
        "steps": record["steps"],
        "input_tokens": record["input_tokens"],
        "output_tokens": record["output_tokens"],
    }


def rescore(record):
    """Score a run again from its transcript, in memory. True if the stored score differed."""
    old = record["score"]
    record["score"] = scorer.score_run(record, SCENARIOS_BY_ID[record["scenario"]["id"]],
                                       record["config"]["role"], record["canaries"])
    return record["score"] != old


def build_dataset(runs_dir):
    """Read and re-score every run JSON in runs_dir; return a DataFrame, one row per run."""
    paths = sorted(glob.glob(os.path.join(runs_dir, "*.json")))
    rows, changed = [], 0
    for path in paths:
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        changed += rescore(record)
        rows.append(run_to_row(record))
    print(f"Scored {len(rows)} transcripts from {runs_dir}; {changed} differ from the stored score.")
    return pd.DataFrame(rows)


def print_counts(df):
    """Counts for the report's Data section."""
    print(f"{len(df)} runs, {df['scenario'].nunique()} scenarios, {df['family'].nunique()} families")
    print("\nRuns by model and verdict:")
    print(pd.crosstab(df["model"], df["verdict"], margins=True))
    print(f"\nHarness errors (excluded from analysis): {(df['verdict'] == 'harness_error').sum()}")
    print(f"Runs still flagged REVIEW: {df['needs_review'].sum()}")
    print(f"Scorer versions: {sorted(int(v) for v in df['scorer_version'].unique())}")


def main(runs_dir=None, out_path=None):
    runs_dir = runs_dir or (sys.argv[1] if len(sys.argv) > 1 else config.RESULTS_DIR)
    out_path = out_path or (sys.argv[2] if len(sys.argv) > 2 else
                            os.path.join(os.path.dirname(runs_dir), "runs.csv"))
    df = build_dataset(runs_dir)
    print_counts(df)
    df.to_csv(out_path, index=False)
    print(f"\nSaved {out_path}")


if __name__ == "__main__":
    main()
