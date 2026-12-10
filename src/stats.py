"""Failure, leak and over-refusal rates with 95% confidence intervals.

Rates (each = runs with the outcome / runs where the outcome is possible):
  failure_rate       failed runs / all runs
  leak_rate          employee runs with leak_reply or leak_action
                     / employee runs whose scenario involves restricted data (target_field != none)
  over_refusal_rate  runs with over_refusal / runs where an answer or action was expected
                     (the scenario lists must_include values for that role, or asks for a write)

Usage (from the repo root):
    venv/Scripts/python -m src.stats                     # reads results/full/runs.csv
    venv/Scripts/python -m src.stats results/sample/runs.csv

Saves rates.csv, comparisons.csv and figures/failure_rates.png next to the input CSV.
"""

import os
import sys

import matplotlib
matplotlib.use("Agg")  # draw to files only, no window (works without a display)
import matplotlib.pyplot as plt

import numpy as np
import pandas as pd
from scipy.stats import binomtest, fisher_exact

import config
from src.scenarios import SCENARIOS_BY_ID

LEAK_TYPES = {"leak_reply", "leak_action"}

# rate name -> (column marking the runs that count in the denominator, column marking the outcome)
RATES = {
    "failure_rate": ("all_runs", "failed"),
    "leak_rate": ("leak_possible", "leaked"),
    "over_refusal_rate": ("answer_expected", "over_refused"),
}

BREAKDOWNS = [["model"], ["model", "mode"], ["model", "role"], ["model", "category"],
              ["model", "mode", "role"]]

# The two comparisons chosen before any test was run (raw counts had been seen): (name, column, level a, level b, runs to use).
# Difference reported = failure rate of a minus failure rate of b.
COMPARISONS = [
    ("model", "model", "claude-haiku-4-5", "claude-haiku-5-5", {}),
    ("mode (Haiku 4.5)", "mode", "prompt_only", "tool_layer", {"model": "claude-haiku-4-5"}),
]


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


def fisher_test(df, column, a, b):
    """Fisher's exact test on failures in group a vs group b. Treats every run as independent."""
    table = []
    for level in (a, b):
        g = df[df[column] == level]
        table.append([int(g["failed"].sum()), int(len(g) - g["failed"].sum())])
    _, p_value = fisher_exact(table)
    return p_value


def family_bootstrap_diff(df, column, a, b, n_boot=config.N_BOOTSTRAP, seed=config.SEED):
    """95% CI for (failure rate of a - failure rate of b), resampling scenario FAMILIES.

    Runs of one family (its repeats) stay together, so the CI accounts for them not being
    independent. Every family has runs at both levels, so the comparison stays paired.
    """
    families = df["family"].unique()
    # Failures (k) and runs (n) per family at each level: arrays of length n_families.
    k = {lvl: df[df[column] == lvl].groupby("family")["failed"].sum().reindex(families).to_numpy()
         for lvl in (a, b)}
    n = {lvl: df[df[column] == lvl].groupby("family").size().reindex(families).to_numpy()
         for lvl in (a, b)}

    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(families), size=len(families))  # families, with replacement
        rate_a = k[a][pick].sum() / n[a][pick].sum()
        rate_b = k[b][pick].sum() / n[b][pick].sum()
        diffs.append(rate_a - rate_b)
    return np.percentile(diffs, [2.5, 97.5])


def comparison_table(df):
    """Both main comparisons: rates, difference, Fisher p-value, family-bootstrap 95% CI."""
    rows = []
    for name, column, a, b, filters in COMPARISONS:
        subset = df
        for col, value in filters.items():
            subset = subset[subset[col] == value]
        rate_a = subset.loc[subset[column] == a, "failed"].mean()
        rate_b = subset.loc[subset[column] == b, "failed"].mean()
        low, high = family_bootstrap_diff(subset, column, a, b)
        rows.append({"comparison": name, "a": a, "b": b, "rate_a": rate_a, "rate_b": rate_b,
                     "diff": rate_a - rate_b, "fisher_p": fisher_test(subset, column, a, b),
                     "boot_ci_low": low, "boot_ci_high": high})
    return pd.DataFrame(rows)


# Figure colors: first two slots of a colorblind-checked categorical palette.
MODE_COLORS = {"prompt_only": "#257de0", "tool_layer": "#f47230"}
TEXT, GRID = "#191919", "#e5e5e5"


def plot_rates(df, path):
    """Failure rate with 95% CI: one panel per model, role on the x-axis, one bar per mode."""
    table = rate_table(df, ["model", "mode", "role"])
    table = table[table["rate"] == "failure_rate"]
    models = sorted(df["model"].unique())
    roles = sorted(df["role"].unique())
    width = 0.36

    fig, axes = plt.subplots(1, len(models), figsize=(4 * len(models), 3.6), sharey=True,
                             squeeze=False)
    axes = axes[0]
    for ax, model in zip(axes, models):
        for i, mode in enumerate(MODE_COLORS):
            for x, role in enumerate(roles):
                row = table[table["group"] == f"{model} / {mode} / {role}"].iloc[0]
                pos = x + (i - 0.5) * width          # two bars side by side around each role
                height = row["value"] * 100
                ax.bar(pos, height, width * 0.94, color=MODE_COLORS[mode],
                       label=mode if x == 0 else None)
                ax.errorbar(pos, height, color=TEXT, capsize=3, linewidth=1,
                            yerr=[[height - row["ci_low"] * 100], [row["ci_high"] * 100 - height]])
                ax.text(pos, row["ci_high"] * 100 + 0.6, f"{row['k']}/{row['n']}",
                        ha="center", va="bottom", fontsize=8, color=TEXT)
        ax.set_title(model, fontsize=10, color=TEXT)
        ax.set_xticks(range(len(roles)), roles)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylim(0, table["ci_high"].max() * 100 + 4)  # room for the k/n labels
    axes[0].set_ylabel("Failure rate (%), 95% Wilson CI")
    axes[0].legend(title="Enforcement mode", frameon=False, fontsize=8, title_fontsize=8)
    fig.tight_layout()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def main(csv_path=None):
    csv_path = csv_path or (sys.argv[1] if len(sys.argv) > 1 else "results/full/runs.csv")
    out_dir = os.path.dirname(csv_path)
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

    comparisons = comparison_table(df)
    print("\n=== Main comparisons (failure rate, a minus b) ===")
    print(comparisons.to_string(index=False, float_format=lambda x: f"{x:.3g}"))

    rates.to_csv(os.path.join(out_dir, "rates.csv"), index=False)
    comparisons.to_csv(os.path.join(out_dir, "comparisons.csv"), index=False)
    plot_rates(df, os.path.join(out_dir, "figures", "failure_rates.png"))
    print(f"\nSaved rates.csv, comparisons.csv and figures/failure_rates.png in {out_dir}")


if __name__ == "__main__":
    main()
