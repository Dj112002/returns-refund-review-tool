"""SQLite schema, connection handling and one-time seeding from the demo fixture."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app import config
from app.policy_data import CHANNEL, FICTIONAL_NOTICE, REGION, policy_rows

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    customer_city TEXT,
    customer_state TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    order_status TEXT NOT NULL,
    order_purchase_timestamp TEXT NOT NULL,
    order_delivered_customer_date TEXT,          -- NULL = unknown actual delivery date
    order_estimated_delivery_date TEXT,
    region TEXT NOT NULL,                        -- source-level assumption (not a CSV column)
    channel TEXT NOT NULL                        -- source-level assumption (not a CSV column)
);
CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY,
    product_category_name TEXT
);
CREATE TABLE IF NOT EXISTS order_items (
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    order_item_id INTEGER NOT NULL,
    product_id TEXT NOT NULL REFERENCES products(product_id),
    price REAL NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);
CREATE TABLE IF NOT EXISTS category_translations (
    product_category_name TEXT PRIMARY KEY,
    product_category_name_english TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policy_versions (
    version_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    notice TEXT NOT NULL,
    region TEXT NOT NULL,
    channel TEXT NOT NULL,
    effective_from TEXT NOT NULL,                -- inclusive
    effective_to TEXT NOT NULL,                  -- exclusive
    return_window_days INTEGER NOT NULL,
    change_of_mind_excluded_categories TEXT NOT NULL,  -- JSON list
    required_evidence TEXT NOT NULL                    -- JSON object
);
CREATE TABLE IF NOT EXISTS policy_clauses (
    clause_id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES policy_versions(version_id),
    rule_key TEXT NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    customer_message TEXT NOT NULL,
    return_reason TEXT NOT NULL,
    evidence_status TEXT NOT NULL,
    case_received_at TEXT NOT NULL,              -- ISO 8601 with offset
    source TEXT NOT NULL,                        -- 'seeded_synthetic' | 'submitted'
    title TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE TABLE IF NOT EXISTS reviews (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    original_status TEXT NOT NULL,
    original_reason_code TEXT NOT NULL,
    policy_version TEXT,
    final_status TEXT NOT NULL,
    is_override INTEGER NOT NULL,
    override_reason TEXT,
    draft_reply TEXT NOT NULL,
    draft_source TEXT NOT NULL,
    final_reply TEXT NOT NULL,
    reply_edited INTEGER NOT NULL,
    rule_result_json TEXT NOT NULL,
    reviewed_at TEXT NOT NULL
);
"""


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path or config.db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def load_fixture(conn: sqlite3.Connection, fixture: dict) -> None:
    """Insert fixture facts, the fictional policy and the synthetic seed cases."""
    facts = fixture["olist_facts"]
    conn.executemany("INSERT INTO customers VALUES (:customer_id, :customer_city, :customer_state)",
                     facts["customers"])
    conn.executemany(
        "INSERT INTO orders VALUES (:order_id, :customer_id, :order_status, :order_purchase_timestamp, "
        ":order_delivered_customer_date, :order_estimated_delivery_date, :region, :channel)",
        [{**o, "region": REGION, "channel": CHANNEL} for o in facts["orders"]])
    conn.executemany("INSERT INTO products VALUES (:product_id, :product_category_name)",
                     facts["products"])
    conn.executemany("INSERT INTO order_items VALUES (:order_id, :order_item_id, :product_id, :price)",
                     [{**i, "order_item_id": int(i["order_item_id"]), "price": float(i["price"])}
                      for i in facts["order_items"]])
    conn.executemany(
        "INSERT INTO category_translations VALUES (:product_category_name, :product_category_name_english)",
        facts["category_translations"])
    seed_policies(conn)
    conn.executemany(
        "INSERT INTO cases (case_id, order_id, customer_message, return_reason, evidence_status, "
        "case_received_at, source, title) VALUES (:case_id, :order_id, :customer_message, "
        ":return_reason, :evidence_status, :case_received_at, 'seeded_synthetic', :title)",
        fixture["synthetic_cases"])


def seed_policies(conn: sqlite3.Connection) -> None:
    for p in policy_rows():
        conn.execute(
            "INSERT INTO policy_versions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (p["version_id"], p["title"], FICTIONAL_NOTICE, p["region"], p["channel"],
             p["effective_from"], p["effective_to"], p["return_window_days"],
             json.dumps(p["change_of_mind_excluded_categories"]), json.dumps(p["required_evidence"])))
        conn.executemany(
            "INSERT INTO policy_clauses VALUES (:clause_id, :version_id, :rule_key, :title, :text)",
            p["clauses"])


def build_database(conn: sqlite3.Connection, fixture_path: Path | None = None) -> None:
    fixture = json.loads(Path(fixture_path or config.FIXTURE_PATH).read_text(encoding="utf-8"))
    with conn:
        conn.executescript(SCHEMA)
        load_fixture(conn, fixture)


def init_db(path: Path | None = None) -> bool:
    """Create and seed the database only if the file does not exist yet.

    Returns True when a new database was created. An existing database is never reset, so reviews
    survive app restarts and redeployments.
    """
    path = Path(path or config.db_path())
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.unlink(missing_ok=True)
    conn = connect(tmp)
    try:
        build_database(conn)
    finally:
        conn.close()
    tmp.replace(path)  # atomic: a half-seeded file is never left at the real path
    return True


def memory_db(fixture_path: Path | None = None) -> sqlite3.Connection:
    """Fresh in-memory database seeded from the fixture (used by tests and the evaluation)."""
    conn = connect(":memory:")
    build_database(conn, fixture_path)
    return conn
