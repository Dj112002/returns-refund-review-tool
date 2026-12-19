"""Typed models shared by the repository, rule engine, drafting and API layers."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class ReturnReason(str, Enum):
    change_of_mind = "change_of_mind"
    damaged_item = "damaged_item"
    other = "other"


class EvidenceStatus(str, Enum):
    none = "none"
    photo_provided = "photo_provided"


class Status(str, Enum):
    eligible = "eligible"
    not_eligible = "not_eligible"
    needs_evidence = "needs_evidence"
    manual_review = "manual_review"


class OrderItem(BaseModel):
    order_item_id: int
    product_id: str
    category_pt: Optional[str] = None  # Olist product_category_name (blank -> None)
    category_en: Optional[str] = None  # from translation CSV when available
    price: float

    @property
    def category(self) -> Optional[str]:
        """Category label used by the rules: English if translated, else Portuguese, else None."""
        return self.category_en or self.category_pt


class Order(BaseModel):
    order_id: str
    order_status: str
    purchase_timestamp: datetime                 # order_purchase_timestamp
    delivered_customer_date: Optional[datetime]  # order_delivered_customer_date; None = unknown
    estimated_delivery_date: Optional[datetime]
    customer_city: Optional[str]
    customer_state: Optional[str]
    region: str   # source-level assumption, not a CSV column
    channel: str  # source-level assumption, not a CSV column
    items: list[OrderItem]
    assumed_fields: list[str] = Field(default_factory=lambda: ["region", "channel"])


class PolicyClause(BaseModel):
    clause_id: str
    version_id: str
    rule_key: str
    title: str
    text: str


class PolicyVersion(BaseModel):
    version_id: str
    title: str
    region: str
    channel: str
    effective_from: str  # inclusive, YYYY-MM-DD
    effective_to: str    # exclusive, YYYY-MM-DD
    return_window_days: int
    change_of_mind_excluded_categories: list[str]
    required_evidence: dict[str, str]  # return_reason -> required evidence status
    clauses: list[PolicyClause] = Field(default_factory=list)


class CaseInput(BaseModel):
    order_id: str
    customer_message: str
    return_reason: ReturnReason
    evidence_status: EvidenceStatus
    case_received_at: datetime  # timezone-aware


class TraceStep(BaseModel):
    check: str
    outcome: str  # pass | fail | stop | info
    detail: str


class RuleResult(BaseModel):
    status: Status
    reason_code: str
    policy_version: Optional[str]
    clause_ids: list[str]
    facts_used: dict[str, Any]
    trace: list[TraceStep]
