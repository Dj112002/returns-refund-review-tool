"""Read the subset of the Olist CSV archive this MVP needs (read-only).

Only five files are used: orders, order items, products, customers and the category translation.
Reviews, payments, geolocation and sellers are intentionally not read.
Blank strings are preserved as None (e.g. an unknown order_delivered_customer_date).
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterator, Optional

FILES = {
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "products": "olist_products_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "translations": "product_category_name_translation.csv",
}

COLUMNS = {
    "orders": ["order_id", "customer_id", "order_status", "order_purchase_timestamp",
               "order_delivered_customer_date", "order_estimated_delivery_date"],
    "order_items": ["order_id", "order_item_id", "product_id", "price"],
    "products": ["product_id", "product_category_name"],
    "customers": ["customer_id", "customer_city", "customer_state"],
    "translations": ["product_category_name", "product_category_name_english"],
}


def _blank_to_none(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    return value or None


def read_table(archive_dir: Path, table: str) -> Iterator[dict]:
    """Yield rows with only the needed columns. utf-8-sig strips the BOM in the translation CSV."""
    path = Path(archive_dir) / FILES[table]
    with path.open("r", encoding="utf-8-sig", newline="") as fh:  # read-only
        reader = csv.DictReader(fh)
        missing = [c for c in COLUMNS[table] if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path.name} is missing expected columns: {missing}")
        for row in reader:
            yield {c: _blank_to_none(row[c]) for c in COLUMNS[table]}
