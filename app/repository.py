"""All SQL lives here. Every query is parameterized; callers get typed models back."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Optional

from app.models import CaseInput, Order, OrderItem, PolicyClause, PolicyVersion


def _dt(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value) if value else None


def get_order(conn: sqlite3.Connection, order_id: str) -> Optional[Order]:
    row = conn.execute(
        """SELECT o.order_id, o.order_status, o.order_purchase_timestamp,
                  o.order_delivered_customer_date, o.order_estimated_delivery_date,
                  o.region, o.channel, c.customer_city, c.customer_state
           FROM orders o LEFT JOIN customers c ON c.customer_id = o.customer_id
           WHERE o.order_id = ?""",
        (order_id,),
    ).fetchone()
    if row is None:
        return None
    items = conn.execute(
        """SELECT i.order_item_id, i.product_id, i.price, p.product_category_name AS category_pt,
                  t.product_category_name_english AS category_en
           FROM order_items i
           LEFT JOIN products p ON p.product_id = i.product_id
           LEFT JOIN category_translations t ON t.product_category_name = p.product_category_name
           WHERE i.order_id = ? ORDER BY i.order_item_id""",
        (order_id,),
    ).fetchall()
    return Order(
        order_id=row["order_id"],
        order_status=row["order_status"],
        purchase_timestamp=_dt(row["order_purchase_timestamp"]),
        delivered_customer_date=_dt(row["order_delivered_customer_date"]),
        estimated_delivery_date=_dt(row["order_estimated_delivery_date"]),
        customer_city=row["customer_city"],
        customer_state=row["customer_state"],
        region=row["region"],
        channel=row["channel"],
        items=[OrderItem(**dict(i)) for i in items],
    )


def _policy_from_row(conn: sqlite3.Connection, row: sqlite3.Row) -> PolicyVersion:
    clauses = conn.execute(
        "SELECT clause_id, version_id, rule_key, title, text FROM policy_clauses "
        "WHERE version_id = ? ORDER BY clause_id",
        (row["version_id"],),
    ).fetchall()
    return PolicyVersion(
        version_id=row["version_id"], title=row["title"], region=row["region"],
        channel=row["channel"], effective_from=row["effective_from"],
        effective_to=row["effective_to"], return_window_days=row["return_window_days"],
        change_of_mind_excluded_categories=json.loads(row["change_of_mind_excluded_categories"]),
        required_evidence=json.loads(row["required_evidence"]),
        clauses=[PolicyClause(**dict(c)) for c in clauses],
    )


def find_applicable_policies(conn: sqlite3.Connection, purchase_date: str, region: str,
                             channel: str) -> list[PolicyVersion]:
    """Policies whose scope covers the purchase date (from inclusive, to exclusive)."""
    rows = conn.execute(
        """SELECT * FROM policy_versions
           WHERE region = ? AND channel = ? AND effective_from <= ? AND ? < effective_to
           ORDER BY version_id""",
        (region, channel, purchase_date, purchase_date),
    ).fetchall()
    return [_policy_from_row(conn, r) for r in rows]


def get_policy(conn: sqlite3.Connection, version_id: str) -> Optional[PolicyVersion]:
    row = conn.execute("SELECT * FROM policy_versions WHERE version_id = ?", (version_id,)).fetchone()
    return _policy_from_row(conn, row) if row else None


def list_seeded_cases(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT case_id, title, order_id, customer_message, return_reason, evidence_status, "
        "case_received_at FROM cases WHERE source = 'seeded_synthetic' ORDER BY case_id"
    ).fetchall()
    return [dict(r) for r in rows]


def get_case(conn: sqlite3.Connection, case_id: str) -> Optional[dict]:
    row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    return dict(row) if row else None


def case_input(case: dict) -> CaseInput:
    return CaseInput(
        order_id=case["order_id"], customer_message=case["customer_message"],
        return_reason=case["return_reason"], evidence_status=case["evidence_status"],
        case_received_at=datetime.fromisoformat(case["case_received_at"]),
    )


def create_case(conn: sqlite3.Connection, inp: CaseInput) -> str:
    case_id = "N-" + uuid.uuid4().hex[:10]
    with conn:
        conn.execute(
            "INSERT INTO cases (case_id, order_id, customer_message, return_reason, evidence_status, "
            "case_received_at, source) VALUES (?, ?, ?, ?, ?, ?, 'submitted')",
            (case_id, inp.order_id, inp.customer_message, inp.return_reason.value,
             inp.evidence_status.value, inp.case_received_at.isoformat()),
        )
    return case_id


def save_review(conn: sqlite3.Connection, record: dict) -> dict:
    record = {**record, "reviewed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with conn:
        cur = conn.execute(
            """INSERT INTO reviews (case_id, original_status, original_reason_code, policy_version,
                   final_status, is_override, override_reason, draft_reply, draft_source,
                   final_reply, reply_edited, rule_result_json, reviewed_at)
               VALUES (:case_id, :original_status, :original_reason_code, :policy_version,
                   :final_status, :is_override, :override_reason, :draft_reply, :draft_source,
                   :final_reply, :reply_edited, :rule_result_json, :reviewed_at)""",
            record,
        )
    return {**record, "review_id": cur.lastrowid}


def list_reviews(conn: sqlite3.Connection, case_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT review_id, case_id, original_status, original_reason_code, policy_version, "
        "final_status, is_override, override_reason, draft_source, reply_edited, final_reply, "
        "reviewed_at FROM reviews WHERE case_id = ? ORDER BY review_id DESC",
        (case_id,),
    ).fetchall()
    return [dict(r) for r in rows]
