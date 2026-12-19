from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app import db
from app.models import CaseInput, Order, OrderItem, PolicyVersion
from app.policy_data import policy_rows

TZ = ZoneInfo("America/Sao_Paulo")


@pytest.fixture
def policies() -> dict[str, PolicyVersion]:
    return {p["version_id"]: PolicyVersion(**p) for p in policy_rows()}


@pytest.fixture
def conn():
    c = db.memory_db()
    yield c
    c.close()


def make_order(purchase="2017-10-02 10:56:33", delivered="2017-10-10 21:25:13",
               categories=("housewares",)) -> Order:
    return Order(
        order_id="test-order", order_status="delivered",
        purchase_timestamp=datetime.fromisoformat(purchase),
        delivered_customer_date=datetime.fromisoformat(delivered) if delivered else None,
        estimated_delivery_date=None, customer_city="sao paulo", customer_state="SP",
        region="BR", channel="olist_marketplace",
        items=[OrderItem(order_item_id=i + 1, product_id=f"p{i}", category_en=c, category_pt=c and "pt",
                         price=10.0) for i, c in enumerate(categories)],
    )


def make_case(received: str, reason="change_of_mind", evidence="none") -> CaseInput:
    ts = datetime.fromisoformat(received)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=TZ)
    return CaseInput(order_id="test-order", customer_message="msg", return_reason=reason,
                     evidence_status=evidence, case_received_at=ts)
