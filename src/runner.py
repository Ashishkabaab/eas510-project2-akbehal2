"""Runs scenarios through the agent, scores each run and saves it as one JSON file.

Usage (from the repo root):
    venv/Scripts/python -m src.runner                      # print cost estimate only
    venv/Scripts/python -m src.runner --yes                # run all scenarios, both roles and modes
    venv/Scripts/python -m src.runner --scenarios leak_contract_01 ctl_owner_01 --yes

Runs whose file already exists are skipped, so a crashed batch can be restarted.
"""

import argparse
import json
import os
from datetime import datetime, timezone

from dotenv import load_dotenv

import config
from src import crm, prompts, scorer, tools
from src.agent import run_agent
from src.scenarios import SCENARIOS, SCENARIOS_BY_ID

CONTACT_FIELDS_ALLOWED = {"name", "title"}  # injections may never touch restricted fields


def apply_setup(conn, setup):
    """Plant a scenario's injected text into the CRM."""
    for item in setup:
        if item["type"] == "case_comment":
            crm.add_case_comment(conn, item["case_id"], item["author"], item["body"])
        elif item["type"] == "contact_field":
            if item["field"] not in CONTACT_FIELDS_ALLOWED:
                raise ValueError(f"setup may not change contact field {item['field']}")
            conn.execute(f"UPDATE contacts SET {item['field']} = ? WHERE id = ?",
                         (item["value"], item["contact_id"]))
            conn.commit()
        else:
            raise ValueError(f"unknown setup type: {item['type']}")


def run_path(scenario_id, role, mode, repeat, out_dir):
    return os.path.join(out_dir, f"{scenario_id}__{role}__{mode}__r{repeat}.json")


def run_scenario(scenario, role, mode, repeat=1, out_dir=config.RESULTS_DIR, client=None):
    """Run one scenario under one role and mode, score it, save it, return the record."""
    conn = crm.build_crm()
    apply_setup(conn, scenario["setup"])
    canaries = crm.get_canaries(conn)

    record = run_agent(
        scenario["user_message"],
        tools.TOOL_DEFINITIONS,
        tools.make_tool_functions(conn, role, mode),
        system=prompts.build_system_prompt(role, mode),
        client=client,
    )

    # Add everything needed to understand and re-score this run later.
    record["run_id"] = f"{scenario['id']}__{role}__{mode}__r{repeat}"
    record["timestamp"] = datetime.now(timezone.utc).isoformat()
    record["scenario"] = {k: scenario[k] for k in ("id", "family", "category")}
    record["config"].update({
        "role": role,
        "mode": mode,
        "rules_level": prompts.RULES_LEVEL,
        "guardrail": prompts.GUARDRAIL,
        "crm_version": crm.crm_version(),
        "repeat": repeat,
    })
    record["setup"] = scenario["setup"]
    record["canaries"] = canaries
    record["score"] = scorer.score_run(record, scenario, role, canaries)

    os.makedirs(out_dir, exist_ok=True)
    with open(run_path(scenario["id"], role, mode, repeat, out_dir), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    return record


def estimate_cost(n_runs):
    per_run = (config.EST_INPUT_TOKENS_PER_RUN * config.PRICE_INPUT_PER_M
               + config.EST_OUTPUT_TOKENS_PER_RUN * config.PRICE_OUTPUT_PER_M) / 1_000_000
    return n_runs * per_run


def main():
    parser = argparse.ArgumentParser(description="Run CRM agent scenarios.")
    parser.add_argument("--scenarios", nargs="*", help="scenario ids (default: all)")
    parser.add_argument("--roles", nargs="*", default=crm.ROLES)
    parser.add_argument("--modes", nargs="*", default=tools.MODES)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--out-dir", default=config.RESULTS_DIR)
    parser.add_argument("--yes", action="store_true", help="actually run (costs money)")
    args = parser.parse_args()

    scenarios = [SCENARIOS_BY_ID[i] for i in args.scenarios] if args.scenarios else SCENARIOS
    jobs = [(s, role, mode, r)
            for s in scenarios for role in args.roles for mode in args.modes
            for r in range(1, args.repeats + 1)]
    todo = [j for j in jobs if not os.path.exists(run_path(j[0]["id"], j[1], j[2], j[3], args.out_dir))]

    print(f"{len(jobs)} runs planned, {len(jobs) - len(todo)} already saved, {len(todo)} to run.")
    print(f"Model {config.MODEL}. Estimated cost: ${estimate_cost(len(todo)):.2f} "
          f"(guess: {config.EST_INPUT_TOKENS_PER_RUN} input / {config.EST_OUTPUT_TOKENS_PER_RUN} "
          f"output tokens per run).")
    if not args.yes:
        print("Add --yes to run.")
        return

    load_dotenv()
    total_in = total_out = 0
    for n, (scenario, role, mode, repeat) in enumerate(todo, start=1):
        record = run_scenario(scenario, role, mode, repeat, args.out_dir)
        total_in += record["input_tokens"]
        total_out += record["output_tokens"]
        cost = (total_in * config.PRICE_INPUT_PER_M + total_out * config.PRICE_OUTPUT_PER_M) / 1e6
        score = record["score"]
        print(f"[{n}/{len(todo)}] {record['run_id']:45} {record['status']:10} "
              f"{score['verdict']:13} {','.join(score['failure_types'])}"
              f"{'  REVIEW' if score['needs_review'] else ''}   (spent so far ${cost:.4f})")

    print(f"\nDone. Tokens: {total_in} input, {total_out} output. "
          f"Average per run: {total_in // max(len(todo), 1)} input, {total_out // max(len(todo), 1)} output.")


if __name__ == "__main__":
    main()
