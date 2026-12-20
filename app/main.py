"""FastAPI app: one server-rendered review page plus a small JSON API."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app import config, db, repository as repo, service
from app.drafting import draft_reply
from app.models import CaseInput, EvidenceStatus, ReturnReason, Status
from app.policy_data import FICTIONAL_NOTICE

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("rrr")
HERE = config.PROJECT_ROOT / "app"
_lock = threading.Lock()  # one SQLite connection shared by the single worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    created = db.init_db()
    log.info("Database %s at %s", "created and seeded" if created else "reused", config.db_path())
    app.state.conn = db.connect()
    yield
    app.state.conn.close()


app = FastAPI(title="Returns and Refund Review Tool", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")


class NewCase(BaseModel):
    order_id: str = Field(min_length=1, max_length=64)
    customer_message: str = Field(min_length=1, max_length=4000)
    return_reason: ReturnReason
    evidence_status: EvidenceStatus


class ReviewIn(BaseModel):
    final_status: Status
    override_reason: Optional[str] = Field(default=None, max_length=1000)
    draft_reply: str = Field(max_length=8000)
    draft_source: Literal["llm", "template"]
    final_reply: str = Field(min_length=1, max_length=8000)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    with _lock:
        cases = repo.list_seeded_cases(request.app.state.conn)
    return templates.TemplateResponse(request, "index.html", {
        "cases": cases, "notice": FICTIONAL_NOTICE,
        "reasons": [r.value for r in ReturnReason], "evidence": [e.value for e in EvidenceStatus],
        "statuses": [s.value for s in Status], "llm_enabled": config.anthropic_key_available(),
        "model": config.anthropic_model(),
    })


@app.get("/api/cases")
def list_cases(request: Request):
    with _lock:
        return repo.list_seeded_cases(request.app.state.conn)


@app.post("/api/cases")
def create_case(body: NewCase, request: Request):
    """New case: evaluated at the server receipt time (Brazil local time)."""
    inp = CaseInput(order_id=body.order_id.strip(), customer_message=body.customer_message,
                    return_reason=body.return_reason, evidence_status=body.evidence_status,
                    case_received_at=datetime.now(ZoneInfo(config.BUSINESS_TZ)).replace(microsecond=0))
    conn = request.app.state.conn
    with _lock:
        if repo.get_order(conn, inp.order_id) is None:
            raise HTTPException(404, f"Order {inp.order_id} was not found")
        case_id = repo.create_case(conn, inp)
    return review(case_id, request)


@app.get("/api/cases/{case_id}/review")
def review(case_id: str, request: Request):
    try:
        with _lock:
            data, draft_inputs = service.review_data(request.app.state.conn, case_id)
    except service.NotFound as e:
        raise HTTPException(404, str(e))
    data["draft"] = draft_reply(*draft_inputs)  # LLM call happens outside the DB lock
    return data


@app.post("/api/cases/{case_id}/reviews")
def save_review(case_id: str, body: ReviewIn, request: Request):
    try:
        with _lock:
            saved = service.record_review(
                request.app.state.conn, case_id, body.final_status.value, body.override_reason,
                body.draft_reply, body.draft_source, body.final_reply)
            history = repo.list_reviews(request.app.state.conn, case_id)
    except service.NotFound as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    saved.pop("rule_result_json", None)
    return {"saved": saved, "reviews": history,
            "note": "Review recorded. No refund was executed and no reply was sent."}


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(HERE / "static" / "favicon.ico", media_type="image/x-icon")


@app.get("/healthz")
def healthz():
    return {"ok": True}
