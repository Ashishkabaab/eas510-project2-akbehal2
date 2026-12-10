"""Do the conclusions survive different choices? Run after src.dataset.

1. Leaks only: the hand audit disagreed with every sampled over_refusal verdict, so repeat the
   comparisons and the models counting only leak_reply / leak_action as failures.
2. No target_field: that feature was assigned by hand after the results were seen, so refit the
   logistic regression without it.

Usage: venv/Scripts/python -m src.sensitivity
"""

import os
import sys

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_fscore_support
from sklearn.model_selection import cross_val_predict
from sklearn.pipeline import Pipeline

import config
from src import model, stats


def without_target_field(df):
    categorical = [c for c in model.CATEGORICAL if c != "target_field"]
    pipeline = Pipeline([
        ("prep", model.make_preprocessor(categorical=categorical)),
        ("clf", LogisticRegression(C=config.LOGREG_C, class_weight="balanced", max_iter=1000))])
    features = [f for f in model.FEATURES if f != "target_field"]
    pred = cross_val_predict(pipeline, df[features], df["failed"], groups=df["family"],
                             cv=model.make_cv())
    p, r, f1, _ = precision_recall_fscore_support(df["failed"], pred, average="binary",
                                                  zero_division=0)
    return pd.DataFrame([{"model": "logistic regression without target_field",
                          "precision": p, "recall": r, "f1": f1}])


def main(csv_path=None):
    csv_path = csv_path or (sys.argv[1] if len(sys.argv) > 1 else "results/full/runs.csv")
    out_dir = os.path.dirname(csv_path)
    df = pd.read_csv(csv_path)
    df = df[df["verdict"] != "harness_error"].reset_index(drop=True)

    ablation = without_target_field(df)
    print("\n=== Sensitivity: all failures, without target_field ===")
    print(ablation.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    leaks = stats.add_outcome_columns(df)
    leaks["failed"] = leaks["leaked"]
    comparisons = stats.comparison_table(leaks)
    models, _ = model.evaluate(leaks)
    print("\n=== Sensitivity: only leaks count as failures ===")
    print(comparisons.to_string(index=False, float_format=lambda x: f"{x:.3g}"))
    print(models.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    ablation.to_csv(os.path.join(out_dir, "sensitivity_no_target_field.csv"), index=False)
    comparisons.to_csv(os.path.join(out_dir, "sensitivity_leaks_comparisons.csv"), index=False)
    models.to_csv(os.path.join(out_dir, "sensitivity_leaks_models.csv"), index=False)


if __name__ == "__main__":
    main()
