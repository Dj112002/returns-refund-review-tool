"""Deterministic, rule-based return recommendation. Pure Python: no SQL, no LLM.

Check order (first stop wins):
  1. exactly one policy matches purchase date + region + channel   else manual_review
  2. actual delivery date is known                                 else manual_review
  3. request is not earlier than delivery                          else manual_review
  4. request date <= delivery date + window days (inclusive)       else not_eligible
  5. reason is change_of_mind or damaged_item                      else manual_review
  6. change_of_mind: item exception by category                    not_eligible / manual_review
  7. required evidence for the reason is present                   else needs_evidence
  8. otherwise                                                     eligible
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import BUSINESS_TZ
from app.models import CaseInput, Order, PolicyVersion, ReturnReason, RuleResult, Status, TraceStep

_TZ = ZoneInfo(BUSINESS_TZ)


def local_date(ts: datetime) -> date:
    """Calendar date in Brazil local time. Naive timestamps (Olist) are already local."""
    if ts.tzinfo is None:
        return ts.date()
    return ts.astimezone(_TZ).date()


def evaluate(order: Order, candidate_policies: list[PolicyVersion], case: CaseInput) -> RuleResult:
    trace: list[TraceStep] = []
    facts: dict = {
        "order_id": order.order_id,
        "purchase_timestamp": order.purchase_timestamp.isoformat(sep=" "),
        "region": order.region,
        "channel": order.channel,
        "actual_delivery_date": (order.delivered_customer_date.isoformat(sep=" ")
                                 if order.delivered_customer_date else None),
        "case_received_at": case.case_received_at.isoformat(),
        "case_received_local_date": local_date(case.case_received_at).isoformat(),
        "return_reason": case.return_reason.value,
        "evidence_status": case.evidence_status.value,
        "item_categories": [i.category for i in order.items],
    }

    def result(status: Status, code: str, policy: PolicyVersion | None, keys: list[str]) -> RuleResult:
        ids = []
        if policy:
            by_key = {c.rule_key: c.clause_id for c in policy.clauses}
            ids = [by_key[k] for k in dict.fromkeys(["scope", *keys]) if k in by_key]
        return RuleResult(status=status, reason_code=code,
                          policy_version=policy.version_id if policy else None,
                          clause_ids=ids, facts_used=facts, trace=trace)

    # 1. Policy selection
    purchase_day = order.purchase_timestamp.date().isoformat()
    if len(candidate_policies) != 1:
        found = [p.version_id for p in candidate_policies]
        trace.append(TraceStep(check="policy_selection", outcome="stop",
                               detail=f"{len(found)} policies match purchase date {purchase_day}, "
                                      f"{order.region}/{order.channel}: {found or 'none'}"))
        return result(Status.manual_review, "NO_SINGLE_POLICY", None, [])
    policy = candidate_policies[0]
    window = policy.return_window_days
    facts["return_window_days"] = window
    trace.append(TraceStep(check="policy_selection", outcome="pass",
                           detail=f"{policy.version_id}: purchase {purchase_day} in "
                                  f"[{policy.effective_from}, {policy.effective_to})"))

    # 2. Delivery date known
    if order.delivered_customer_date is None:
        trace.append(TraceStep(check="delivery_date", outcome="stop",
                               detail="Actual delivery date is not recorded (unknown)"))
        return result(Status.manual_review, "DELIVERY_DATE_UNKNOWN", policy, ["unknown_delivery"])
    delivered = local_date(order.delivered_customer_date)
    received = local_date(case.case_received_at)
    elapsed = (received - delivered).days
    last_day = delivered + timedelta(days=window)
    facts.update(elapsed_days=elapsed, last_eligible_date=last_day.isoformat())
    trace.append(TraceStep(check="delivery_date", outcome="pass", detail=f"Delivered {delivered}"))

    # 3. Request not before delivery
    if elapsed < 0:
        trace.append(TraceStep(check="request_timing", outcome="stop",
                               detail=f"Request on {received} is before delivery on {delivered}"))
        return result(Status.manual_review, "REQUEST_BEFORE_DELIVERY", policy, ["unknown_delivery"])

    # 4. Return window (inclusive of delivery date + window days)
    in_window = elapsed <= window
    trace.append(TraceStep(check="return_window", outcome="pass" if in_window else "fail",
                           detail=f"{elapsed} days elapsed; limit {window} days "
                                  f"(last eligible date {last_day})"))
    if not in_window:
        return result(Status.not_eligible, "OUTSIDE_RETURN_WINDOW", policy, ["return_window"])

    # 5. Reason
    if case.return_reason == ReturnReason.other:
        trace.append(TraceStep(check="return_reason", outcome="stop",
                               detail="Reason 'other' is decided by manual review"))
        return result(Status.manual_review, "REASON_NEEDS_REVIEW", policy,
                      ["return_window", "other_reason"])

    keys = ["return_window"]

    # 6. Item exception (change of mind only)
    if case.return_reason == ReturnReason.change_of_mind:
        keys.append("item_exception")
        cats = facts["item_categories"]
        excluded = set(policy.change_of_mind_excluded_categories)
        hits = [c for c in cats if c in excluded]
        if not cats or any(c is None for c in cats):
            facts["exception_result"] = "category unknown"
            trace.append(TraceStep(check="item_exception", outcome="stop",
                                   detail="At least one item has no category; cannot apply exception"))
            return result(Status.manual_review, "CATEGORY_UNKNOWN", policy, keys)
        if hits and len(hits) == len(cats):
            facts["exception_result"] = f"excluded: {sorted(set(hits))}"
            trace.append(TraceStep(check="item_exception", outcome="fail",
                                   detail=f"{sorted(set(hits))} excluded for change of mind"))
            return result(Status.not_eligible, "ITEM_EXCLUDED_CHANGE_OF_MIND", policy, keys)
        if hits:
            facts["exception_result"] = f"mixed: {sorted(set(hits))} with other categories"
            trace.append(TraceStep(check="item_exception", outcome="stop",
                                   detail="Order mixes excluded and non-excluded items"))
            return result(Status.manual_review, "MIXED_EXCLUDED_ITEMS", policy, keys)
        facts["exception_result"] = "no excluded items"
        trace.append(TraceStep(check="item_exception", outcome="pass",
                               detail=f"No item in {sorted(excluded)}"))
    else:
        facts["exception_result"] = "not applicable (exception covers change of mind only)"
        trace.append(TraceStep(check="item_exception", outcome="info",
                               detail="Not applicable to this reason"))

    # 7. Required evidence
    required = policy.required_evidence.get(case.return_reason.value)
    facts["required_evidence"] = required
    if required:
        keys.append("evidence")
        if case.evidence_status.value != required:
            trace.append(TraceStep(check="evidence", outcome="fail",
                                   detail=f"Requires {required}; have {case.evidence_status.value}"))
            return result(Status.needs_evidence, "PHOTO_REQUIRED", policy, keys)
        trace.append(TraceStep(check="evidence", outcome="pass", detail=f"{required} on file"))
    else:
        trace.append(TraceStep(check="evidence", outcome="info",
                               detail="No evidence required for this reason"))

    # 8. Eligible
    return result(Status.eligible, "WITHIN_WINDOW", policy, keys)

