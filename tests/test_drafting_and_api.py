"""Reply grounding, fallback labeling, override audit trail and DB init behaviour."""

import pytest
from fastapi.testclient import TestClient

from app import db, drafting
from app.models import Status
from app.rules import evaluate
from tests.conftest import make_case, make_order


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "sub" / "test.sqlite"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_template_fallback_is_labeled_and_grounded(policies, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    order = make_order(categories=("health_beauty",))
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-10-15 10:00:00"))
    d = drafting.draft_reply(r, order, [], "msg")
    assert d["source"] == "template" and d["source_label"].startswith("TEMPLATE FALLBACK")
    assert drafting.canonical_sentence(r) in d["reply"]
    assert d["checks"] == []


def test_consistency_check_rejects_contradictions(policies):
    r = evaluate(make_order(), [policies["BR-OLIST-v2"]], make_case("2017-12-30 10:00:00"))
    assert r.status == Status.not_eligible
    good = drafting.compose(drafting.canonical_sentence(r), "Reply if the date looks wrong.")
    assert drafting.check_consistency(good, r) == []
    bad = drafting.compose(drafting.canonical_sentence(r), "Actually it is eligible for a return.")
    assert drafting.check_consistency(bad, r)
    paid = drafting.compose(drafting.canonical_sentence(r), "Your refund has been issued.")
    assert drafting.check_consistency(paid, r)
    assert drafting.check_consistency("Hello, sure thing.", r)


def test_llm_text_that_fails_checks_falls_back(policies, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(drafting, "llm_explanation", lambda *a: "Good news, your refund has been issued.")
    order = make_order()
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-10-15 10:00:00"))
    d = drafting.draft_reply(r, order, [], "msg")
    assert d["source"] == "template" and "consistency" in d["source_label"]
    assert d["rejected_text"] == "Good news, your refund has been issued."


def test_review_page_and_seeded_case(client):
    page = client.get("/")
    assert page.status_code == 200 and "favicon.svg" in page.text
    # Asset links must be relative: behind Azure's HTTPS proxy, absolute http:// links get blocked.
    assert "http://" not in page.text and 'href="/static/app.css"' in page.text
    assert "Built by" in page.text and "https://www.linkedin.com/in/junaidaftab11/" in page.text
    # LinkedIn and GitHub icons sit inside the credit links, hidden from screen readers.
    credit = page.text.split('class="credit"', 1)[1].split("</p>", 1)[0]
    assert credit.count('aria-hidden="true" focusable="false"') == 2
    assert 'd="M20.447 20.452' in credit and 'd="M12 .297' in credit
    assert client.get("/favicon.ico").headers["content-type"] == "image/x-icon"
    assert client.get("/static/apple-touch-icon.png").status_code == 200
    data = client.get("/api/cases/C07/review").json()
    assert data["result"]["status"] == "manual_review"
    assert "actual_delivery_date" in data["order_missing"]
    assert data["draft"]["source"] == "template"
    assert [c["clause_id"] for c in data["clauses"]] == data["result"]["clause_ids"]


def test_new_case_uses_server_time_and_unknown_order_404(client):
    body = {"order_id": "0030d783f979fbc5981e75613b057344", "customer_message": "hi",
            "return_reason": "change_of_mind", "evidence_status": "none"}
    data = client.post("/api/cases", json=body).json()
    assert data["case"]["source"] == "submitted"
    assert data["case"]["case_received_at"].startswith(("2026", "2027", "2028", "2029", "203"))
    assert data["result"]["status"] == "not_eligible"  # years after delivery
    assert client.post("/api/cases", json={**body, "order_id": "nope"}).status_code == 404


def test_override_requires_reason_and_is_recorded(client):
    draft = client.get("/api/cases/C08/review").json()["draft"]
    base = {"draft_reply": draft["reply"], "draft_source": draft["source"], "final_reply": draft["reply"]}
    r = client.post("/api/cases/C08/reviews", json={**base, "final_status": "eligible"})
    assert r.status_code == 422
    r = client.post("/api/cases/C08/reviews", json={**base, "final_status": "eligible",
                                                    "override_reason": "Photo received by phone",
                                                    "final_reply": draft["reply"] + " Edited."})
    saved = r.json()["saved"]
    assert saved["original_status"] == "needs_evidence" and saved["final_status"] == "eligible"
    assert saved["is_override"] == 1 and saved["override_reason"] == "Photo received by phone"
    assert saved["reply_edited"] == 1 and saved["reviewed_at"]
    assert "No refund was executed" in r.json()["note"]
    ok = client.post("/api/cases/C08/reviews", json={**base, "final_status": "needs_evidence"}).json()
    assert ok["saved"]["is_override"] == 0 and len(ok["reviews"]) == 2


def test_init_db_seeds_once_and_never_resets(tmp_path):
    path = tmp_path / "nested" / "dir" / "r.sqlite"
    assert db.init_db(path) is True
    conn = db.connect(path)
    conn.execute("INSERT INTO cases (case_id, order_id, customer_message, return_reason, "
                 "evidence_status, case_received_at, source) VALUES ('X', 'o', 'm', 'other', 'none', "
                 "'2018-01-01T00:00:00-02:00', 'submitted')")
    conn.commit(); conn.close()
    assert db.init_db(path) is False
    conn = db.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM cases WHERE case_id = 'X'").fetchone()[0] == 1


def test_echoed_decision_sentence_is_stripped(policies, monkeypatch):
    """If the model repeats the canonical sentence, only the copy is removed; the rest is checked."""
    order = make_order()
    r = evaluate(order, [policies["BR-OLIST-v2"]], make_case("2017-12-30 10:00:00"))
    canonical = drafting.canonical_sentence(r)

    class FakeResponse:
        stop_reason = "end_turn"
        content = [type("B", (), {"type": "text", "text": canonical + " Reply if the date is wrong."})()]

    class FakeClient:
        def __init__(self, **kw):
            self.messages = self
        def create(self, **kw):
            return FakeResponse()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(drafting.anthropic, "Anthropic", FakeClient)
    d = drafting.draft_reply(r, order, [], "msg")
    assert d["source"] == "llm" and d["explanation"] == "Reply if the date is wrong."
    assert d["reply"].count(canonical) == 1
