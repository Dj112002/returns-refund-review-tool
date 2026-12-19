"""Generate or refresh data/fixture/demo_fixture.json from the local Olist CSV archive.

Usage:
    python -m scripts.build_fixture --archive ./archive

The archive is opened read-only. The output fixture contains:
  * olist_facts   - rows copied from the CSVs (only the columns the app needs)
  * synthetic_cases - hand-written scenarios from data/fixture/scenarios.json, bound to a matching
                      real order; their messages, reasons, evidence, timestamps and labels are synthetic.
Order selection is deterministic (candidates sorted by order_id, first unused match wins).
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.config import BUSINESS_TZ, FIXTURE_PATH, PROJECT_ROOT
from app.olist_csv import FILES, read_table
from app.policy_data import CHANNEL, REGION

SCENARIOS_PATH = PROJECT_ROOT / "data" / "fixture" / "scenarios.json"
POLICY_RANGES = {"v1": ("2016-09-01", "2017-07-01"), "v2": ("2017-07-01", "2019-01-01")}
REQUEST_TIME = time(10, 30)  # synthetic local time-of-day for seeded requests


def load_archive(archive: Path) -> dict:
    translations = {r["product_category_name"]: r["product_category_name_english"]
                    for r in read_table(archive, "translations")}
    products = {r["product_id"]: r for r in read_table(archive, "products")}
    customers = {r["customer_id"]: r for r in read_table(archive, "customers")}
    orders = {r["order_id"]: r for r in read_table(archive, "orders")}
    items: dict[str, list[dict]] = defaultdict(list)
    for r in read_table(archive, "order_items"):
        items[r["order_id"]].append(r)
    return {"translations": translations, "products": products, "customers": customers,
            "orders": orders, "items": items}


def item_categories(data: dict, order_id: str) -> list[str | None]:
    """Category label as the app computes it: English translation, else Portuguese, else None."""
    out = []
    for it in data["items"].get(order_id, []):
        pt = data["products"].get(it["product_id"], {}).get("product_category_name")
        out.append(data["translations"].get(pt) or pt if pt else None)
    return out


def matches(data: dict, order: dict, sel: dict) -> bool:
    oid = order["order_id"]
    if "policy" in sel:
        lo, hi = POLICY_RANGES[sel["policy"]]
        if not (lo <= order["order_purchase_timestamp"][:10] < hi):
            return False
    delivered = order["order_delivered_customer_date"] is not None
    if delivered != sel["delivered"]:
        return False
    if order["order_status"] != sel.get("order_status", "delivered"):
        return False
    if oid not in data["items"] or order["customer_id"] not in data["customers"]:
        return False
    cats = item_categories(data, oid)
    if "mixed_with" in sel:
        known = {c for c in cats if c}
        return sel["mixed_with"] in known and len(known) > 1 and None not in cats
    if "category_pt" in sel:
        pts = [data["products"][it["product_id"]]["product_category_name"] for it in data["items"][oid]]
        return len(pts) == 1 and pts[0] == sel["category_pt"]
    if "category" in sel:
        return len(cats) == 1 and cats[0] == sel["category"]
    return len(cats) == 1


def pick(data: dict, sorted_ids: list[str], sel: dict, used: set[str]) -> str:
    for oid in sorted_ids:
        if oid not in used and matches(data, data["orders"][oid], sel):
            used.add(oid)
            return oid
    raise SystemExit(f"No order matches selector {sel}")


def received_at(order: dict, scenario: dict) -> str:
    tz = ZoneInfo(BUSINESS_TZ)
    if "received_offset_days" in scenario:
        base = datetime.fromisoformat(order["order_delivered_customer_date"]).date()
        day = base + timedelta(days=scenario["received_offset_days"])
    else:
        base = datetime.fromisoformat(order["order_purchase_timestamp"]).date()
        day = base + timedelta(days=scenario["received_offset_days_from_purchase"])
    return datetime.combine(day, REQUEST_TIME, tzinfo=tz).isoformat()


def build(archive: Path) -> dict:
    data = load_archive(archive)
    spec = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    sorted_ids = sorted(data["orders"])
    used: set[str] = set()
    cases = []
    for sc in spec["scenarios"]:
        oid = pick(data, sorted_ids, sc["selector"], used)
        msg = sc["message"]
        if msg.startswith("@"):
            msg = spec["messages"][msg[1:]]
        cases.append({
            "case_id": sc["case_id"], "title": sc["title"], "order_id": oid,
            "customer_message": msg, "return_reason": sc["return_reason"],
            "evidence_status": sc["evidence_status"],
            "case_received_at": received_at(data["orders"][oid], sc),
            "label": sc["expected"],
        })
    extra = [pick(data, sorted_ids, e["selector"], used) for e in spec["extra_lookup_orders"]]

    order_ids = sorted(used)
    orders = [data["orders"][o] for o in order_ids]
    items = [it for o in order_ids for it in data["items"][o]]
    product_ids = sorted({it["product_id"] for it in items})
    products = [data["products"][p] for p in product_ids]
    customers = [data["customers"][o["customer_id"]] for o in orders]
    used_pt = {p["product_category_name"] for p in products if p["product_category_name"]}
    translations = [{"product_category_name": k, "product_category_name_english": v}
                    for k, v in sorted(data["translations"].items()) if k in used_pt]

    return {
        "meta": {
            "description": "Self-contained demo fixture for the Returns and Refund Review Tool.",
            "olist_source_files": sorted(FILES.values()),
            "olist_facts_note": "olist_facts rows are copied verbatim (selected columns only) from the "
                                "Brazilian E-Commerce Public Dataset by Olist. Blank values are null.",
            "source_level_assumptions": {
                "region": REGION, "channel": CHANNEL,
                "note": "Not CSV columns. Applied to every Olist order as documented assumptions."},
            "synthetic_note": "synthetic_cases (messages, reasons, evidence, case_received_at, labels) "
                              "are invented for the demo. Times are America/Sao_Paulo.",
            "extra_lookup_orders": extra,
        },
        "olist_facts": {
            "orders": orders, "order_items": items, "products": products,
            "customers": customers, "category_translations": translations,
        },
        "synthetic_cases": cases,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--archive", type=Path, default=PROJECT_ROOT / "archive")
    ap.add_argument("--out", type=Path, default=FIXTURE_PATH)
    args = ap.parse_args()
    fixture = build(args.archive)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(fixture, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.out} ({len(fixture['olist_facts']['orders'])} orders, "
          f"{len(fixture['synthetic_cases'])} synthetic cases)")


if __name__ == "__main__":
    main()
