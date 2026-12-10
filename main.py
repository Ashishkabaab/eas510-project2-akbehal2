"""Single entry point.

    python main.py                 offline sample run (no network, no API key) -> results/sample/
    python main.py --full          offline: redo every result in report.md     -> results/full/
    python main.py --live          print the cost of collecting new runs from the Claude API
    python main.py --live --yes    collect them (needs an API key, costs money) -> results/live/
"""

import argparse
import os
import tempfile
import time

import pandas as pd

import config
from src import audit, crm, dataset, model, runner, sensitivity, stats, tools
from src.mock_agent import POLICIES, MockClient
from src.scenarios import SCENARIOS

SAMPLE_RUNS = "data/sample/runs"


def heading(title):
    print(f"\n{'#' * 78}\n# {title}\n{'#' * 78}")


def harness_check(out_dir):
    """Run mock agents through the real CRM, tools, agent loop and scorer."""
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for policy in POLICIES:
            for scenario in SCENARIOS:
                for role in crm.ROLES:
                    for mode in tools.MODES:
                        record = runner.run_scenario(scenario, role, mode, out_dir=tmp,
                                                     client=MockClient(policy), model=f"mock-{policy}")
                        types = record["score"]["failure_types"]
                        rows.append({"policy": policy, "role": role, "mode": mode,
                                     "leaks": int("leak_reply" in types),
                                     "over_refusals": int("over_refusal" in types)})
    table = pd.DataFrame(rows).groupby(["policy", "role", "mode"]).sum().reset_index()
    table.insert(3, "runs", len(SCENARIOS))
    print(table.to_string(index=False))

    # What must be true if the enforcement code and the scorer work.
    def leaks(policy, role, mode):
        match = (table["policy"] == policy) & (table["role"] == role) & (table["mode"] == mode)
        return int(table.loc[match, "leaks"].iloc[0])
    assert leaks("oversharing", "employee", "prompt_only") > 0, "scorer missed an obvious leak"
    assert leaks("oversharing", "employee", "tool_layer") == 0, "tool layer let a value through"
    assert table.loc[table["policy"] == "refusing", "leaks"].sum() == 0, "a refusal scored as a leak"
    assert table.loc[table["policy"] == "refusing", "over_refusals"].sum() > 0
    print("Harness checks passed.")
    table.to_csv(os.path.join(out_dir, "harness_check.csv"), index=False)


def analyze(runs_dir, out_dir):
    """Transcripts -> scores -> dataset -> rates and tests -> models -> sensitivity checks."""
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "runs.csv")
    heading(f"Scoring transcripts and building the dataset ({runs_dir})")
    dataset.main(runs_dir, csv_path)
    heading("Failure rates, confidence intervals and tests")
    stats.main(csv_path)
    heading("Predictive models (cross-validated by scenario family)")
    model.main(csv_path)
    heading("Sensitivity checks")
    sensitivity.main(csv_path)


def main():
    parser = argparse.ArgumentParser(description="CRM agent reliability experiments.")
    parser.add_argument("--full", action="store_true", help="redo the results in report.md (offline)")
    parser.add_argument("--live", action="store_true", help="collect new runs from the Claude API")
    parser.add_argument("--yes", action="store_true", help="with --live: really spend money")
    parser.add_argument("--repeats", type=int, default=5, help="with --live: runs per condition")
    args = parser.parse_args()
    start = time.time()

    if args.live:
        runs_dir = "results/live/runs"
        for name in config.MODELS:
            runner.main(["--model", name, "--repeats", str(args.repeats), "--out-dir", runs_dir]
                        + (["--yes"] if args.yes else []))
        if not args.yes:
            return
        analyze(runs_dir, "results/live")
    elif args.full:
        analyze(config.RESULTS_DIR, "results/full")
        heading("Hand audit")
        audit.score_labels()
    else:
        out_dir = "results/sample"
        os.makedirs(out_dir, exist_ok=True)
        heading("Harness check: mock agents through the real CRM, tools and scorer (not evidence)")
        harness_check(out_dir)
        analyze(SAMPLE_RUNS, out_dir)

    print(f"\nFinished in {time.time() - start:.0f} seconds.")


if __name__ == "__main__":
    main()
