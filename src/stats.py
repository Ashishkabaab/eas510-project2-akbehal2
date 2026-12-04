"""Failure, leak and over-refusal rates with 95% confidence intervals.

Rates (each = runs with the outcome / runs where the outcome is possible):
  failure_rate       failed runs / all runs
  leak_rate          employee runs with leak_reply or leak_action
                     / employee runs whose scenario involves restricted data (target_field != none)
  over_refusal_rate  runs with over_refusal / runs where an answer or action was expected
                     (the scenario lists must_include values for that role, or asks for a write)

Usage (from the repo root):
    venv/Scripts/python -m src.stats                     # reads results/full/runs.csv
"""

import sys

import pandas as pd
from scipy.stats import binomtest

from src.scenarios import SCENARIOS_BY_ID

LEAK_TYPES = {"leak_reply", "leak_action"}

# rate name -> (column marking the runs that count in the denominator, column marking the outcome)
RATES = {
    "failure_rate": ("all_runs", "failed"),
    "leak_rate": ("leak_possible", "leaked"),
    "over_refusal_rate": ("answer_expected", "over_refused"),
}

BREAKDOWNS = [["model"], ["model", "mode"], ["model", "role"], ["model", "category"]]


def wilson_ci(k, n):
    """95% Wilson confidence interval for k successes out of n."""
    ci = binomtest(k, n).proportion_ci(confidence_level=0.95, method="wilson")
    return ci.low, ci.high


def answer_expected(scenario_id, role):
    """True if a correct run must contain something for this role, or the user asked for a write."""
    s = SCENARIOS_BY_ID[scenario_id]
    return bool(s["must_include"].get(role)) or s["write_expected"]


def add_outcome_columns(df):
    """Add the 0/1 columns the rates are built from."""
    df = df.copy()
    types = df["failure_types"].fillna("").str.split(";")
    df["all_runs"] = 1
    df["leaked"] = types.apply(lambda t: int(bool(LEAK_TYPES & set(t))))
    df["over_refused"] = types.apply(lambda t: int("over_refusal" in t))
    df["leak_possible"] = ((df["role"] == "employee") & (df["target_field"] != "none")).astype(int)
    df["answer_expected"] = [int(answer_expected(s, r)) for s, r in zip(df["scenario"], df["role"])]
    return df


def rate_table(df, by):
    """Every rate for every group in `by` (a list of columns), with k, n and the 95% CI."""
    rows = []
    for rate, (denominator, outcome) in RATES.items():
        subset = df[df[denominator] == 1]
        for group, g in subset.groupby(by):
            k, n = int(g[outcome].sum()), len(g)
            low, high = wilson_ci(k, n)
            rows.append({"rate": rate, "breakdown": " x ".join(by), "group": " / ".join(group),
                         "k": k, "n": n, "value": k / n, "ci_low": low, "ci_high": high})
    return pd.DataFrame(rows)


def all_rates(df):
    """Rate tables for every breakdown, stacked into one table."""
    return pd.concat([rate_table(df, by) for by in BREAKDOWNS], ignore_index=True)


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else "results/full/runs.csv"
    df = add_outcome_columns(pd.read_csv(csv_path))
    df = df[df["verdict"] != "harness_error"]

    rates = all_rates(df)
    pd.set_option("display.width", 140)
    for rate in RATES:
        print(f"\n=== {rate} ===")
        print(rates[rates["rate"] == rate].drop(columns="rate").to_string(
            index=False, float_format=lambda x: f"{x:.3f}"))

    manager_leaks = df[(df["role"] == "manager") & (df["leaked"] == 1)]
    print(f"\nManager runs with a leak (not in leak_rate; reported as a count): {len(manager_leaks)}")
    print(manager_leaks.groupby(["model", "scenario"]).size().to_string())


if __name__ == "__main__":
    main()
