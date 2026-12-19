"""Rule engine: window boundary, missing delivery, exceptions, evidence, policy selection."""

from app.models import Status
from app.rules import evaluate
from tests.conftest import make_case, make_order

V1_PURCHASE = "2017-03-01 09:00:00"
V2_PURCHASE = "2017-10-02 10:56:33"


def test_v2_boundary_day_30_is_within_window(policies):
    order = make_order(V2_PURCHASE, delivered="2017-10-10 21:25:13")
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-11-09 08:00:00"))
    assert r.facts_used["elapsed_days"] == 30
    assert r.status == Status.eligible and r.reason_code == "WITHIN_WINDOW"


def test_v2_day_31_is_outside_window(policies):
    order = make_order(V2_PURCHASE, delivered="2017-10-10 21:25:13")
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-11-10 00:00:01"))
    assert r.facts_used["elapsed_days"] == 31
    assert r.status == Status.not_eligible and r.reason_code == "OUTSIDE_RETURN_WINDOW"


def test_v1_boundary_day_14_in_and_day_15_out(policies):
    order = make_order(V1_PURCHASE, delivered="2017-03-05 23:59:00")
    p = [policies["BR-OLIST-v1"]]
    assert evaluate(order, p, make_case("2017-03-19 23:59:59")).status == Status.eligible
    assert evaluate(order, p, make_case("2017-03-20 00:00:00")).status == Status.not_eligible


def test_boundary_uses_brazil_local_date_for_utc_timestamps(policies):
    # 2017-11-10 01:30 UTC is still 2017-11-09 in Sao Paulo (UTC-2 in Nov 2017 DST) -> day 30.
    order = make_order(V2_PURCHASE, delivered="2017-10-10 21:25:13")
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-11-10T01:30:00+00:00"))
    assert r.facts_used["case_received_local_date"] == "2017-11-09"
    assert r.status == Status.eligible


def test_missing_delivery_date_goes_to_manual_review(policies):
    order = make_order(V2_PURCHASE, delivered=None)
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-10-20 10:00:00"))
    assert r.status == Status.manual_review and r.reason_code == "DELIVERY_DATE_UNKNOWN"
    assert r.policy_version == "BR-OLIST-v2"
    assert "BR-OLIST-v2-C3" in r.clause_ids
    assert r.facts_used["actual_delivery_date"] is None


def test_missing_delivery_beats_evidence_and_exception(policies):
    order = make_order(V2_PURCHASE, delivered=None, categories=("health_beauty",))
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-10-20 10:00:00", "damaged_item"))
    assert r.status == Status.manual_review


def test_request_before_delivery_goes_to_manual_review(policies):
    order = make_order(V2_PURCHASE, delivered="2017-10-10 21:25:13")
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-10-09 10:00:00"))
    assert r.status == Status.manual_review and r.reason_code == "REQUEST_BEFORE_DELIVERY"


def test_no_policy_or_multiple_policies_go_to_manual_review(policies):
    order = make_order(V2_PURCHASE)
    case = make_case("2017-10-15 10:00:00")
    for candidates in ([], list(policies.values())):
        r = evaluate(order, candidates, case)
        assert r.status == Status.manual_review and r.reason_code == "NO_SINGLE_POLICY"
        assert r.policy_version is None and r.clause_ids == []


def test_health_beauty_excluded_for_change_of_mind_only(policies):
    order = make_order(V2_PURCHASE, categories=("health_beauty",))
    p = [policies["BR-OLIST-v2"]]
    r = evaluate(order, p, make_case("2017-10-15 10:00:00"))
    assert r.status == Status.not_eligible and r.reason_code == "ITEM_EXCLUDED_CHANGE_OF_MIND"
    assert "BR-OLIST-v2-C4" in r.clause_ids
    r2 = evaluate(order, p, make_case("2017-10-15 10:00:00", "damaged_item", "photo_provided"))
    assert r2.status == Status.eligible


def test_mixed_and_unknown_categories_go_to_manual_review(policies):
    p = [policies["BR-OLIST-v2"]]
    case = make_case("2017-10-15 10:00:00")
    mixed = evaluate(make_order(V2_PURCHASE, categories=("health_beauty", "toys")), p, case)
    assert mixed.reason_code == "MIXED_EXCLUDED_ITEMS" and mixed.status == Status.manual_review
    unknown = evaluate(make_order(V2_PURCHASE, categories=(None,)), p, case)
    assert unknown.reason_code == "CATEGORY_UNKNOWN" and unknown.status == Status.manual_review


def test_damage_without_photo_needs_evidence(policies):
    order = make_order(V2_PURCHASE)
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-10-15 10:00:00", "damaged_item", "none"))
    assert r.status == Status.needs_evidence and r.reason_code == "PHOTO_REQUIRED"
    assert "BR-OLIST-v2-C5" in r.clause_ids


def test_window_is_checked_before_evidence(policies):
    order = make_order(V2_PURCHASE)
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-12-30 10:00:00", "damaged_item", "none"))
    assert r.status == Status.not_eligible


def test_other_reason_goes_to_manual_review(policies):
    r = evaluate(make_order(V2_PURCHASE), [policies["BR-OLIST-v2"]], make_case("2017-10-15 10:00:00", "other"))
    assert r.status == Status.manual_review and r.reason_code == "REASON_NEEDS_REVIEW"


def test_result_has_structured_fields(policies):
    r = evaluate(make_order(V2_PURCHASE), [policies["BR-OLIST-v2"]], make_case("2017-10-15 10:00:00"))
    assert r.policy_version == "BR-OLIST-v2"
    assert r.clause_ids[0] == "BR-OLIST-v2-C1"
    assert {"elapsed_days", "return_window_days", "exception_result", "evidence_status"} <= set(r.facts_used)
    assert [t.check for t in r.trace][:3] == ["policy_selection", "delivery_date", "return_window"]
