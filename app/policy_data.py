"""FICTIONAL marketplace return policy used for the demo.

This is NOT a real Olist policy. It is seeded into SQLite (policy_versions / policy_clauses)
and the backend always reads it back from the database.
"""

from __future__ import annotations

FICTIONAL_NOTICE = "Fictional demo policy - not an actual Olist or legal policy."
REGION = "BR"
CHANNEL = "olist_marketplace"

_VERSIONS = [
    ("BR-OLIST-v1", "2016-09-01", "2017-07-01", 14),
    ("BR-OLIST-v2", "2017-07-01", "2019-01-01", 30),
]

EXCLUDED_CHANGE_OF_MIND = ["health_beauty"]
REQUIRED_EVIDENCE = {"damaged_item": "photo_provided"}


def _clauses(version_id: str, start: str, end: str, days: int) -> list[dict]:
    c = lambda n, key, title, text: {  # noqa: E731
        "clause_id": f"{version_id}-C{n}", "version_id": version_id,
        "rule_key": key, "title": title, "text": text,
    }
    return [
        c(1, "scope", "Scope",
          f"This fictional policy applies to orders placed in region {REGION} through channel "
          f"{CHANNEL} with a purchase timestamp on or after {start} and before {end}."),
        c(2, "return_window", "Return window",
          f"An eligible return may be requested up to {days} calendar days after the actual "
          f"delivery date. Days are counted in Brazil local time (America/Sao_Paulo); a request "
          f"received on the delivery date plus {days} days is within the window."),
        c(3, "unknown_delivery", "Unknown delivery date",
          "If the actual delivery date is not recorded, or the request predates delivery, the "
          "case must be sent to manual review."),
        c(4, "item_exception", "Item exception",
          "Items in the health_beauty category cannot be returned for change of mind. Orders that "
          "mix excluded and non-excluded items, or have an unknown category, go to manual review."),
        c(5, "evidence", "Evidence for damage claims",
          "A damage claim requires a photo of the damaged item. Without a photo the case is put "
          "on hold until evidence is provided."),
        c(6, "other_reason", "Other reasons",
          "Return reasons other than change of mind or damage are decided by manual review."),
    ]


def policy_rows() -> list[dict]:
    rows = []
    for version_id, start, end, days in _VERSIONS:
        rows.append({
            "version_id": version_id,
            "title": f"Fictional Brazilian Marketplace Returns Policy ({version_id})",
            "region": REGION, "channel": CHANNEL,
            "effective_from": start, "effective_to": end,
            "return_window_days": days,
            "change_of_mind_excluded_categories": EXCLUDED_CHANGE_OF_MIND,
            "required_evidence": REQUIRED_EVIDENCE,
            "clauses": _clauses(version_id, start, end, days),
        })
    return rows
