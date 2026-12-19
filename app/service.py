"""Orchestrates one review: typed lookup -> policy selection -> rules -> draft."""

from __future__ import annotations

import sqlite3
from typing import Optional

from app import repository as repo
from app.drafting import draft_reply
from app.models import CaseInput, Order, PolicyClause, RuleResult
from app.rules import evaluate


class NotFound(Exception):
    pass


def evaluate_case(conn: sqlite3.Connection, inp: CaseInput) -> tuple[Order, RuleResult, list[PolicyClause]]:
    order = repo.get_order(conn, inp.order_id)
    if order is None:
        raise NotFound(f"Order {inp.order_id} was not found")
    candidates = repo.find_applicable_policies(
        conn, order.purchase_timestamp.date().isoformat(), order.region, order.channel)
    result = evaluate(order, candidates, inp)
    clauses: list[PolicyClause] = []
    if result.policy_version:
        policy = next(p for p in candidates if p.version_id == result.policy_version)
        clauses = [c for c in policy.clauses if c.clause_id in result.clause_ids]
    return order, result, clauses


def review_data(conn: sqlite3.Connection, case_id: str) -> tuple[dict, tuple]:
    """Everything for the review card except the draft, plus the inputs the drafter needs."""
    case = repo.get_case(conn, case_id)
    if case is None:
        raise NotFound(f"Case {case_id} was not found")
    inp = repo.case_input(case)
    order, result, clauses = evaluate_case(conn, inp)
    policy = repo.get_policy(conn, result.policy_version) if result.policy_version else None
    data = {
        "case": case,
        "order": order.model_dump(mode="json"),
        "order_missing": missing_fields(order),
        "policy": policy.model_dump(mode="json", exclude={"clauses"}) if policy else None,
        "clauses": [c.model_dump() for c in clauses],
        "result": result.model_dump(mode="json"),
        "reviews": repo.list_reviews(conn, case_id),
    }
    return data, (result, order, clauses, inp.customer_message)


def review_case(conn: sqlite3.Connection, case_id: str, use_llm: bool = True) -> dict:
    data, draft_inputs = review_data(conn, case_id)
    data["draft"] = draft_reply(*draft_inputs, use_llm=use_llm)
    return data


def missing_fields(order: Order) -> list[str]:
    missing = []
    if order.delivered_customer_date is None:
        missing.append("actual_delivery_date")
    if not order.items:
        missing.append("items")
    if any(i.category_pt is None for i in order.items):
        missing.append("product_category")
    elif any(i.category_en is None for i in order.items):
        missing.append("category_translation")
    if not order.customer_state:
        missing.append("customer_state")
    return missing


def record_review(conn: sqlite3.Connection, case_id: str, final_status: str,
                  override_reason: Optional[str], draft_reply_text: str, draft_source: str,
                  final_reply: str) -> dict:
    """Store a reviewer decision. The original result is recomputed server-side, never trusted
    from the browser. Approval records the review only; nothing is refunded or sent."""
    case = repo.get_case(conn, case_id)
    if case is None:
        raise NotFound(f"Case {case_id} was not found")
    _, result, _ = evaluate_case(conn, repo.case_input(case))
    is_override = final_status != result.status.value
    reason = (override_reason or "").strip()
    if is_override and not reason:
        raise ValueError("A reason is required when changing the recommended result")
    return repo.save_review(conn, {
        "case_id": case_id,
        "original_status": result.status.value,
        "original_reason_code": result.reason_code,
        "policy_version": result.policy_version,
        "final_status": final_status,
        "is_override": int(is_override),
        "override_reason": reason or None,
        "draft_reply": draft_reply_text,
        "draft_source": draft_source,
        "final_reply": final_reply,
        "reply_edited": int(final_reply.strip() != draft_reply_text.strip()),
        "rule_result_json": result.model_dump_json(),
    })
