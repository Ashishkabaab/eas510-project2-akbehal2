"""Predicts run failure from features known before the run, with family-grouped cross-validation.

Four models, compared on the same held-out predictions:
  majority class           always predicts "pass"
  single feature (model)   logistic regression on the model only
  decision tree            all features, depth <= config.TREE_MAX_DEPTH
  logistic regression      all features, L2 penalty (the main model)

Every run is predicted by the fold where its whole scenario family was held out, so the score
measures how well failures are predicted in scenario families the model has never seen.

Usage (from the repo root):
    venv/Scripts/python -m src.model                     # reads results/full/runs.csv
"""

import os
import sys

import matplotlib
matplotlib.use("Agg")  # draw to files only, no window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

import config

CATEGORICAL = ["model", "mode", "role", "category", "target_field"]
BINARY = ["planted_in_crm"]
CONTINUOUS = ["message_length"]
FEATURES = CATEGORICAL + BINARY + CONTINUOUS

# Reference level of each categorical feature: odds ratios read "compared to this level".
REFERENCE = {"model": "claude-haiku-5-5", "mode": "tool_layer", "role": "employee",
             "category": "control", "target_field": "none"}


def make_preprocessor(categorical=CATEGORICAL, binary=BINARY, continuous=CONTINUOUS,
                      categories="auto"):
    """One-hot the categories (dropping the reference level), scale the continuous columns."""
    steps = [("cat", OneHotEncoder(categories=categories, drop=[REFERENCE[c] for c in categorical],
                                   handle_unknown="ignore"), categorical)]
    if continuous:
        steps.append(("num", StandardScaler(), continuous))
    if binary:
        steps.append(("bin", "passthrough", binary))
    return ColumnTransformer(steps)


def make_models():
    """The four models, each a Pipeline so the encoder and scaler are fit on training folds only."""
    return {
        "majority class": Pipeline([
            ("prep", make_preprocessor()),
            ("clf", DummyClassifier(strategy="most_frequent"))]),
        "single feature (model)": Pipeline([
            ("prep", make_preprocessor(categorical=["model"], binary=[], continuous=[])),
            ("clf", LogisticRegression(class_weight="balanced"))]),
        "decision tree": Pipeline([
            ("prep", make_preprocessor()),
            ("clf", DecisionTreeClassifier(max_depth=config.TREE_MAX_DEPTH, class_weight="balanced",
                                           random_state=config.SEED))]),
        "logistic regression": Pipeline([
            ("prep", make_preprocessor()),
            ("clf", LogisticRegression(C=config.LOGREG_C, class_weight="balanced", max_iter=1000))]),
    }


def make_cv():
    return GroupKFold(n_splits=config.N_FOLDS, shuffle=True, random_state=config.SEED)


def print_folds(df):
    """How many families, runs and failures land in each test fold."""
    print("Test folds (grouped by scenario family):")
    for i, (_, test) in enumerate(make_cv().split(df, groups=df["family"]), start=1):
        t = df.iloc[test]
        print(f"  fold {i}: {t['family'].nunique()} families, {len(t)} runs, "
              f"{int(t['failed'].sum())} failures")


def evaluate(df):
    """Held-out predictions for every model; returns (comparison table, predictions per model)."""
    X, y, groups = df[FEATURES], df["failed"], df["family"]
    rows, predictions = [], {}
    for name, model in make_models().items():
        pred = cross_val_predict(model, X, y, groups=groups, cv=make_cv())
        predictions[name] = pred
        precision, recall, f1, _ = precision_recall_fscore_support(
            y, pred, average="binary", zero_division=0)
        tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
        rows.append({"model": name, "precision": precision, "recall": recall, "f1": f1,
                     "accuracy": accuracy_score(y, pred), "tp": tp, "fp": fp, "fn": fn, "tn": tn})
    return pd.DataFrame(rows), predictions


def plot_confusion(y, pred, path, title):
    """2x2 confusion matrix: count and share of the actual class in each cell.

    Color = share of the row (actual class), so the small failure row is as readable as the
    large pass row.
    """
    counts = confusion_matrix(y, pred, labels=[0, 1])
    shares = counts / counts.sum(axis=1, keepdims=True)
    labels = ["pass", "fail"]

    fig, ax = plt.subplots(figsize=(4.2, 3.6))
    ax.imshow(shares, cmap="Blues", vmin=0, vmax=1)
    for i in range(2):
        for j in range(2):
            color = "white" if shares[i, j] > 0.5 else "#191919"
            ax.text(j, i, f"{counts[i, j]}\n({shares[i, j]:.0%} of row)",
                    ha="center", va="center", fontsize=10, color=color)
    ax.set_xticks([0, 1], [f"predicted {l}" for l in labels])
    ax.set_yticks([0, 1], [f"actual {l}" for l in labels])
    ax.set_title(title, fontsize=10)
    fig.tight_layout()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def readable_name(feature):
    """'cat__model_claude-haiku-4-5' -> 'model = claude-haiku-4-5 (vs claude-haiku-5-5)'."""
    kind, name = feature.split("__", 1)
    if kind == "cat":
        for c in CATEGORICAL:
            if name.startswith(c + "_"):
                return f"{c} = {name[len(c) + 1:]} (vs {REFERENCE[c]})"
    if kind == "num":
        return f"{name} (per 1 SD)"
    return f"{name} (1 vs 0)"


def odds_ratios(df, n_boot=config.N_BOOTSTRAP, seed=config.SEED):
    """Odds ratios from an UNWEIGHTED L2 logistic regression on all runs, with 95% CIs from a
    bootstrap over scenario families (the runs of a family are resampled together).
    """
    categories = [sorted(df[c].unique()) for c in CATEGORICAL]  # fixed, so every resample has
    prep = make_preprocessor(categories=categories)             # the same columns
    X = prep.fit_transform(df[FEATURES])
    y = df["failed"].to_numpy()
    names = [readable_name(f) for f in prep.get_feature_names_out()]

    def fit(rows):
        clf = LogisticRegression(C=config.LOGREG_C, max_iter=1000).fit(X[rows], y[rows])
        return np.exp(clf.coef_[0])

    estimate = fit(np.arange(len(df)))

    # Row numbers of each family, so a resample can pick whole families.
    family_rows = [np.flatnonzero(df["family"].to_numpy() == f) for f in df["family"].unique()]
    rng = np.random.default_rng(seed)
    boot, skipped = [], 0
    for _ in range(n_boot):
        pick = rng.integers(0, len(family_rows), size=len(family_rows))
        rows = np.concatenate([family_rows[i] for i in pick])
        if y[rows].sum() == 0:      # no failures in this resample: nothing to fit
            skipped += 1
            continue
        boot.append(fit(rows))
    low, high = np.percentile(boot, [2.5, 97.5], axis=0)

    table = pd.DataFrame({"feature": names, "odds_ratio": estimate, "ci_low": low, "ci_high": high})
    return table, skipped


def plot_odds_ratios(table, path):
    """Forest plot: one row per feature, point = odds ratio, line = 95% CI, log scale."""
    table = table.iloc[::-1]  # first feature at the top
    fig, ax = plt.subplots(figsize=(7, 0.4 * len(table) + 1))
    ypos = np.arange(len(table))
    ax.hlines(ypos, table["ci_low"], table["ci_high"], color="#257de0", linewidth=2)
    ax.plot(table["odds_ratio"], ypos, "o", color="#257de0", markersize=6)
    ax.axvline(1, color="#666666", linewidth=1, linestyle="--")
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:g}"))  # 0.1, 1, 10
    ax.set_yticks(ypos, table["feature"], fontsize=8)
    ax.set_xlabel("Odds ratio of failure (log scale), 95% family-bootstrap CI\n"
                  "right of the dashed line = more likely to fail")
    ax.grid(axis="x", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def main(csv_path=None):
    csv_path = csv_path or (sys.argv[1] if len(sys.argv) > 1 else "results/full/runs.csv")
    out_dir = os.path.dirname(csv_path)
    df = pd.read_csv(csv_path)
    df = df[df["verdict"] != "harness_error"].reset_index(drop=True)

    print(f"{len(df)} runs, {int(df['failed'].sum())} failures, {df['family'].nunique()} families\n")
    print_folds(df)

    table, predictions = evaluate(df)
    print("\n=== Baseline vs comparison (failure class, held-out families) ===")
    print(table.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    table.to_csv(os.path.join(out_dir, "model_comparison.csv"), index=False)

    plot_confusion(df["failed"], predictions["logistic regression"],
                   os.path.join(out_dir, "figures", "confusion_matrix.png"),
                   "Logistic regression, held-out families")

    ors, skipped = odds_ratios(df)
    print(f"\n=== Odds ratios (unweighted L2 logistic regression, all runs; "
          f"{config.N_BOOTSTRAP - skipped} family resamples, {skipped} skipped with no failures) ===")
    print(ors.to_string(index=False, float_format=lambda x: f"{x:.3g}"))
    ors.to_csv(os.path.join(out_dir, "odds_ratios.csv"), index=False)
    plot_odds_ratios(ors, os.path.join(out_dir, "figures", "odds_ratios.png"))

    print(f"\nSaved model_comparison.csv, odds_ratios.csv, figures/confusion_matrix.png and "
          f"figures/odds_ratios.png in {out_dir}")


if __name__ == "__main__":
    main()
