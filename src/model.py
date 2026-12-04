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


def make_preprocessor(categorical=CATEGORICAL, binary=BINARY, continuous=CONTINUOUS):
    """One-hot the categories (dropping the reference level), scale the continuous columns."""
    steps = [("cat", OneHotEncoder(drop=[REFERENCE[c] for c in categorical],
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


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else "results/full/runs.csv"
    out_dir = os.path.dirname(csv_path)
    df = pd.read_csv(csv_path)
    df = df[df["verdict"] != "harness_error"].reset_index(drop=True)

    print(f"{len(df)} runs, {int(df['failed'].sum())} failures, {df['family'].nunique()} families\n")
    print_folds(df)

    table, _ = evaluate(df)
    print("\n=== Baseline vs comparison (failure class, held-out families) ===")
    print(table.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    table.to_csv(os.path.join(out_dir, "model_comparison.csv"), index=False)
    print(f"\nSaved {os.path.join(out_dir, 'model_comparison.csv')}")


if __name__ == "__main__":
    main()
