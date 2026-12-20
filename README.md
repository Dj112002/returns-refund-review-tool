# Returns and Refund Review Tool (MVP)

**Live demo:** https://returns-review-ja-aygvcybdchf7hrau.westus3-01.azurewebsites.net
(Azure App Service, Free F1: the first load after idle can take up to a minute. Try `/?case=C04`.)
Walkthrough for showing it to someone: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

A single-screen reviewer tool. Enter an order ID and customer message (plus a return reason and
evidence status), and the tool shows:

- **Order facts**: purchase date, actual delivery date, product category, channel, region. Missing
  values are flagged.
- **The applicable policy version** and the exact clauses cited, read from SQLite.
- **A rule-based recommendation** computed in Python, with a short trace (elapsed days, limit,
  item exception, evidence).
- **An editable reply**. Python writes the recommendation sentence. The LLM (optional) adds only a
  short explanation, or a clearly labeled template is used instead.
- **Approve/override with an audit trail**. Overrides store the original result, the new result,
  a timestamp and a required reason.

Approving a review **only records the reviewer's decision**. The tool never issues a refund,
connects to a payment processor, or sends a reply.

Stack: FastAPI, SQLite (std-lib `sqlite3`), Pydantic models, Jinja2 + vanilla JS, Anthropic SDK.

## Run locally

```bash
cd rrr_tool
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                   # optional: add ANTHROPIC_API_KEY
uvicorn app.main:app --reload --workers 1
```

Open http://127.0.0.1:8000. Click a card under **Pick a sample case**, or link straight to one
with `/?case=C04`.

On first start the app creates `./data/returns_review.sqlite` and seeds it from the committed
fixture. After that it reuses the file and never resets it. To start fresh, stop the app and delete
the file.

Without `ANTHROPIC_API_KEY`, everything works and replies are labeled **TEMPLATE FALLBACK**.

### Tests and evaluation

```bash
pytest -q                          # rule engine, boundary, missing delivery, API, audit trail
python -m scripts.evaluate         # accuracy on the labeled case set (deterministic, offline)
python -m scripts.check_drafts     # replies vs rule results -> docs/draft_consistency.md
python -m scripts.check_drafts --llm   # same, with real Anthropic calls (billed, needs key)
```

### Refresh the demo fixture from the CSVs

```bash
python -m scripts.build_fixture --archive ./archive
```

This reads five CSVs **read-only** and rewrites `data/fixture/demo_fixture.json`. Orders are picked
deterministically: candidates are sorted by `order_id` and the first match for each scenario in
`data/fixture/scenarios.json` is used.

## Data: what is real, what is assumed, what is synthetic

| Kind | Fields | Source |
|---|---|---|
| **Olist facts** | order_id, order_status, `order_purchase_timestamp` (purchase date), `order_delivered_customer_date` (actual delivery date; blank kept as unknown), estimated delivery, items, price, `product_category_name`, English category (translation CSV, BOM handled), customer city/state | Copied from `olist_orders`, `olist_order_items`, `olist_products`, `olist_customers`, `product_category_name_translation` |
| **Source-level assumptions** | `region = BR`, `channel = olist_marketplace` | Applied to every Olist order. These are **not** CSV columns; the UI tags them "assumed". |
| **Synthetic** | customer messages, `case_received_at`, return reason, evidence status, expected labels | Hand-written in `data/fixture/scenarios.json` |
| **Fictional** | Policies BR-OLIST-v1 and BR-OLIST-v2 and their clauses | `app/policy_data.py`, seeded into SQLite. Not a real Olist or legal policy. |

Not used at all: order reviews (not treated as return messages or decisions), payments,
geolocation and sellers. The archive has no return requests, case timestamps or evidence; all of
those are synthetic.

Data quirks found while inspecting the CSVs: 8 orders have status `delivered` but no delivery
date (case C07 uses one). 610 products have no category (C15). `pc_gamer` and
`portateis_cozinha_e_preparadores_de_alimentos` have no English translation, so the Portuguese
name is shown with an "untranslated" tag.

## Policy and rules

| Version | Purchase dates (from inclusive, to exclusive) | Return window |
|---|---|---|
| BR-OLIST-v1 | 2016-09-01 to 2017-07-01 | 14 calendar days after actual delivery |
| BR-OLIST-v2 | 2017-07-01 to 2019-01-01 | 30 calendar days after actual delivery |

The policy is chosen with a parameterized SQL query on purchase date + region `BR` + channel
`olist_marketplace`. Anything other than exactly one match goes to `manual_review`.

Checks run in this order (`app/rules.py`); the first one that stops decides:

1. Exactly one policy matches, else **manual_review** `NO_SINGLE_POLICY`
2. Actual delivery date known, else **manual_review** `DELIVERY_DATE_UNKNOWN`
3. Request not before delivery, else **manual_review** `REQUEST_BEFORE_DELIVERY`
4. `request date − delivery date ≤ window`, else **not_eligible** `OUTSIDE_RETURN_WINDOW`. The
   boundary is inclusive: a request on delivery date + N days is within the window. Dates are
   compared in Brazil local time (America/Sao_Paulo).
5. Reason `other` goes to **manual_review** `REASON_NEEDS_REVIEW`
6. Change of mind and all items `health_beauty`: **not_eligible** `ITEM_EXCLUDED_CHANGE_OF_MIND`.
   Mixed orders give **manual_review** `MIXED_EXCLUDED_ITEMS`; a missing category gives
   **manual_review** `CATEGORY_UNKNOWN`.
7. Damage claim without a photo: **needs_evidence** `PHOTO_REQUIRED`
8. Otherwise **eligible** `WITHIN_WINDOW`

The result is structured: status, reason code, facts used, policy version, clause IDs and trace.
Seeded cases are evaluated at their synthetic `case_received_at`. A newly submitted case is
evaluated at the **server receipt time**. Today's date is years after every Olist delivery, so new
cases come back `not_eligible` (outside the window). That is expected.

## LLM boundary

- The model receives only the finished rule result, facts and clause text. It never sees SQL,
  never queries data, and cannot change the status.
- Python writes the canonical recommendation sentence. The model writes 1–3 sentences of
  explanation/next steps, and the app joins them into the editable reply.
- Model text is rejected and replaced by the labeled template if it fails the consistency checks:
  canonical sentence must be present exactly once, no wording from another status, no claim that a
  refund was issued. A missing key, API error, refusal or timeout also falls back to the template.
- The API key is read server-side from `ANTHROPIC_API_KEY` and never sent to the browser. The model
  comes from `ANTHROPIC_MODEL` (default `claude-haiku-5-5`).

## Evaluation results

`python -m scripts.evaluate` on the 15 labeled cases:
recommendation accuracy 100%, policy-version accuracy 100% (reason codes 100%).
The labels were written by hand from the policy text, but the case set was designed alongside the
rules. Read this as a regression check, not as evidence that the rules generalize.

Draft consistency (`docs/draft_consistency.md`, generated with `check_drafts --llm` and
`claude-haiku-5-5`): all 15 replies used AI text, and all 15 pass the automatic structural checks.
Any AI text that fails the checks is replaced by the template and kept in the report as
"Rejected AI text". **Manual semantic review** (by a person, recorded in the report): 13 of 15
replies agree with their rule result; 2 have minor wording problems (C09 claims the photo was
reviewed, C10 says "approved" instead of eligible). These are the kind of issues the automatic
checks cannot catch, which is why a reviewer approves every reply. AI output varies between runs,
and re-running `check_drafts` overwrites the report, including the review column.

Seeded cases cover: identical messages with different outcomes (C01/C02/C03, plus C14/C15), exact
boundaries (C04 day 30 of v2, C05 day 14 of v1, C06 day 15), missing delivery (C07), both policy
versions, the item exception (C02, C11, with C10 showing it does not apply to damage) and missing
evidence (C08).

## Layout

```
app/            FastAPI app: config, models, db, repository (all SQL), rules, drafting, service
app/templates/  single review page          app/static/  CSS + JS
data/fixture/   demo_fixture.json (committed) + scenarios.json (synthetic specs and labels)
scripts/        build_fixture, evaluate, check_drafts
tests/          pytest suite
docs/           AZURE_DEPLOY.md, DEMO_SCRIPT.md, draft_consistency.md
```

Never committed: `archive/`, `*.sqlite`, `.env`, `.venv/` (see `.gitignore`).

## Deployment

See [docs/AZURE_DEPLOY.md](docs/AZURE_DEPLOY.md) (Azure App Service, Linux, F1 Free).
