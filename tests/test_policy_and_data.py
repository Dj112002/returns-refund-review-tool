"""Policy selection from SQLite, typed order lookup and seeded fixture cases."""

import pytest

from app import repository as repo
from app.service import evaluate_case


@pytest.mark.parametrize("day,expected", [
    ("2016-08-31", []), ("2016-09-01", ["BR-OLIST-v1"]), ("2017-06-30", ["BR-OLIST-v1"]),
    ("2017-07-01", ["BR-OLIST-v2"]), ("2018-12-31", ["BR-OLIST-v2"]), ("2019-01-01", []),
])
def test_policy_versions_do_not_overlap(conn, day, expected):
    got = repo.find_applicable_policies(conn, day, "BR", "olist_marketplace")
    assert [p.version_id for p in got] == expected


def test_policy_selection_requires_region_and_channel(conn):
    assert repo.find_applicable_policies(conn, "2017-10-01", "US", "olist_marketplace") == []
    assert repo.find_applicable_policies(conn, "2017-10-01", "BR", "other_channel") == []


def test_policy_query_is_parameterized(conn):
    # An injection attempt is treated as a plain value and matches nothing.
    assert repo.find_applicable_policies(conn, "2017-10-01", "BR' OR '1'='1", "olist_marketplace") == []
    assert repo.get_order(conn, "x' OR '1'='1") is None


def test_get_order_preserves_unknown_delivery(conn):
    order = repo.get_order(conn, "0d3268bad9b086af767785e3f0fc0133")
    assert order.order_status == "delivered"
    assert order.delivered_customer_date is None
    assert order.region == "BR" and order.channel == "olist_marketplace"


def test_get_order_translates_categories(conn):
    order = repo.get_order(conn, "0005a1a1728c9d785b8e2b08b904576c")
    assert order.items[0].category_pt == "beleza_saude"
    assert order.items[0].category_en == "health_beauty"


def test_same_message_different_outcomes(conn):
    cases = {c["case_id"]: c for c in repo.list_seeded_cases(conn)}
    a, b, c = cases["C01"], cases["C02"], cases["C03"]
    assert a["customer_message"] == b["customer_message"] == c["customer_message"]
    results = {k: evaluate_case(conn, repo.case_input(v))[1] for k, v in (("a", a), ("b", b), ("c", c))}
    assert results["a"].status.value == "eligible"
    assert results["b"].reason_code == "ITEM_EXCLUDED_CHANGE_OF_MIND"
    assert results["c"].reason_code == "OUTSIDE_RETURN_WINDOW"


def test_seeded_boundary_cases_are_exactly_on_the_boundary(conn):
    for cid, days in (("C04", 30), ("C05", 14)):
        case = repo.get_case(conn, cid)
        _, result, clauses = evaluate_case(conn, repo.case_input(case))
        assert result.facts_used["elapsed_days"] == days == result.facts_used["return_window_days"]
        assert result.status.value == "eligible"
        assert [c.clause_id for c in clauses] == result.clause_ids


def test_evaluation_command_is_perfect_on_labeled_set():
    from scripts.evaluate import run
    report = run()
    assert report["recommendation_accuracy"] == 1.0
    assert report["policy_selection_accuracy"] == 1.0
