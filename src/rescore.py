"""Re-score saved runs with the current scorer. Offline: no API calls.

Use after changing the scoring rules. Each file's "score" is replaced, and every
change in verdict, failure types or review flag is printed so you can check it.

Usage (from the repo root):
    venv/Scripts/python -m src.rescore                       # default: config.RESULTS_DIR
    venv/Scripts/python -m src.rescore data/sample/runs
"""

import glob
import json
import os
import sys

import config
from src import scorer
from src.scenarios import SCENARIOS_BY_ID


def rescore_file(path):
    """Re-score one run file in place. Returns (old_score, new_score)."""
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    scenario = SCENARIOS_BY_ID[record["scenario"]["id"]]
    old = record.get("score", {})
    new = scorer.score_run(record, scenario, record["config"]["role"], record["canaries"])
    record["score"] = new
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    return old, new


def summary(score):
    flag = " REVIEW" if score.get("needs_review") else ""
    return f"{score.get('verdict')} {score.get('failure_types')}{flag}"


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else config.RESULTS_DIR
    paths = sorted(glob.glob(os.path.join(folder, "*.json")))
    changed = 0
    for path in paths:
        old, new = rescore_file(path)
        if summary(old) != summary(new):
            changed += 1
            print(f"{os.path.basename(path)}\n    before: {summary(old)}\n    after:  {summary(new)}")
    print(f"\nRe-scored {len(paths)} runs with scorer v{scorer.SCORER_VERSION}; {changed} changed.")


if __name__ == "__main__":
    main()
