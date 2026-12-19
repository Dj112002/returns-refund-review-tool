"""Deterministic evaluation of the rule engine against the labeled synthetic case set.

Usage:  python -m scripts.evaluate
Builds a fresh in-memory database from the committed fixture (no network, no LLM), evaluates
every labeled case and reports recommendation accuracy and policy-version selection accuracy.
Exit code is 1 if any case disagrees with its label.
"""

from __future__ import annotations

import json
import sys

from app import config, db, repository as repo
from app.service import evaluate_case


def run() -> dict:
    fixture = json.loads(config.FIXTURE_PATH.read_text(encoding="utf-8"))
    conn = db.memory_db()
    rows = []
    for case in fixture["synthetic_cases"]:
        _, result, _ = evaluate_case(conn, repo.case_input(case))
        label = case["label"]
        rows.append({
            "case_id": case["case_id"], "title": case["title"],
            "expected_status": label["status"], "got_status": result.status.value,
            "expected_policy": label["policy_version"], "got_policy": result.policy_version,
            "expected_code": label["reason_code"], "got_code": result.reason_code,
        })
    n = len(rows)
    return {
        "rows": rows, "n": n,
        "recommendation_accuracy": sum(r["expected_status"] == r["got_status"] for r in rows) / n,
        "policy_selection_accuracy": sum(r["expected_policy"] == r["got_policy"] for r in rows) / n,
        "reason_code_accuracy": sum(r["expected_code"] == r["got_code"] for r in rows) / n,
    }


def main() -> None:
    report = run()
    print(f"{'case':5} {'expected':15} {'got':15} {'policy (exp/got)':28} ok")
    for r in report["rows"]:
        ok = (r["expected_status"] == r["got_status"] and r["expected_policy"] == r["got_policy"]
              and r["expected_code"] == r["got_code"])
        print(f"{r['case_id']:5} {r['expected_status']:15} {r['got_status']:15} "
              f"{r['expected_policy'] + ' / ' + str(r['got_policy']):28} {'yes' if ok else 'NO'}")
    print(f"\nLabeled cases:                 {report['n']}")
    print(f"Recommendation accuracy:       {report['recommendation_accuracy']:.1%}")
    print(f"Policy-version accuracy:       {report['policy_selection_accuracy']:.1%}")
    print(f"Reason-code accuracy (extra):  {report['reason_code_accuracy']:.1%}")
    perfect = all(report[k] == 1.0 for k in
                  ("recommendation_accuracy", "policy_selection_accuracy", "reason_code_accuracy"))
    sys.exit(0 if perfect else 1)


if __name__ == "__main__":
    main()
