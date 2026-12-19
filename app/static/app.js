"use strict";

const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const human = (s) => esc(String(s ?? "").replace(/_/g, " "));
const MISSING = '<span class="missing">● Unknown</span>';

const ICON = {
  check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5 9-10"/></svg>',
  x: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  camera: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>',
  person: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg>',
  stop: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M8 12h8"/></svg>',
  info: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M12 11v6M12 7h.01"/></svg>',
};
const STATUS = {
  eligible: { title: "Eligible for return", icon: ICON.check },
  not_eligible: { title: "Not eligible", icon: ICON.x },
  needs_evidence: { title: "Evidence needed", icon: ICON.camera },
  manual_review: { title: "Manual review", icon: ICON.person },
};
const TRACE_ICON = { pass: ICON.check, fail: ICON.x, stop: ICON.stop, info: ICON.info };

let current = null;  // last review payload
let caseId = null;   // seeded case currently loaded (null = new case)

// ---------- helpers ----------
async function api(url, opts = {}) {
  const res = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = body.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join("; ") : `HTTP ${res.status}`);
  }
  return body;
}

function toast(msg, kind = "ok") {
  const el = document.createElement("div");
  el.className = `toast toast-${kind}`;
  el.textContent = msg;
  $("toasts").appendChild(el);
  setTimeout(() => el.classList.add("out"), 3800);
  setTimeout(() => el.remove(), 4300);
}

const radio = (name) => document.querySelector(`input[name="${name}"]:checked`)?.value;
const setRadio = (name, value) => {
  const el = document.querySelector(`input[name="${name}"][value="${value}"]`);
  if (el) el.checked = true;
};

function formValues() {
  return {
    order_id: $("order_id").value.trim(),
    customer_message: $("customer_message").value,
    return_reason: radio("return_reason"),
    evidence_status: radio("evidence_status"),
  };
}

function setMode() {
  $("case-mode").innerHTML = caseId
    ? `<span class="chip chip-blue">Sample ${esc(caseId)}</span> Uses its synthetic request time. Editing any field starts a new case.`
    : `<span class="chip">New case</span> Uses the server's receipt time (now).`;
  document.querySelectorAll(".sample").forEach((b) => b.classList.toggle("active", b.dataset.case === caseId));
  syncEvidenceTip();
}

function syncEvidenceTip() {
  $("evidence-tip").hidden = !(radio("return_reason") === "damaged_item" && radio("evidence_status") === "none");
}

function showError(msg) {
  $("form-error").textContent = msg;
  $("form-error").hidden = !msg;
}

function setLoading(on) {
  $("loading").hidden = !on;
  if (on) { $("empty").hidden = true; $("results").hidden = true; }
  const btn = $("evaluate-btn");
  btn.disabled = on;
  btn.querySelector(".btn-label").textContent = on ? "Evaluating…" : "Evaluate case";
}

// ---------- intake ----------
async function loadSample(id) {
  showError("");
  setLoading(true);
  try {
    const data = await api(`/api/cases/${encodeURIComponent(id)}/review`);
    $("order_id").value = data.case.order_id;
    $("customer_message").value = data.case.customer_message;
    setRadio("return_reason", data.case.return_reason);
    setRadio("evidence_status", data.case.evidence_status);
    caseId = id;
    setMode();
    render(data);
  } catch (err) { showError(err.message); $("empty").hidden = false; }
  finally { setLoading(false); }
}

document.querySelectorAll(".sample").forEach((b) => b.addEventListener("click", () => loadSample(b.dataset.case)));

$("case-form").addEventListener("input", () => {
  syncEvidenceTip();
  if (caseId) { caseId = null; setMode(); }
});

$("clear-btn").addEventListener("click", () => {
  $("case-form").reset();
  caseId = null; setMode(); showError("");
  $("order_id").focus();
});

$("case-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  showError("");
  setLoading(true);
  try {
    const data = caseId
      ? await api(`/api/cases/${encodeURIComponent(caseId)}/review`)
      : await api("/api/cases", { method: "POST", body: JSON.stringify(formValues()) });
    render(data);
  } catch (err) {
    showError(err.message);
    if (!current) $("empty").hidden = false; else $("results").hidden = false;
  } finally { setLoading(false); }
});

document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && document.activeElement?.closest("#case-form")) {
    e.preventDefault();
    $("case-form").requestSubmit();
  }
});

// ---------- rendering ----------
const fmt = (ts) => (ts ? esc(ts.replace("T", " ").slice(0, 16)) : MISSING);

function render(data) {
  current = data;
  $("empty").hidden = true;
  $("results").hidden = false;
  renderHero(data);
  renderFacts(data);
  renderTrace(data);
  renderPolicy(data);
  renderReply(data);
  renderAudit(data.reviews);
  if (window.innerWidth < 900) $("hero").scrollIntoView({ behavior: "smooth", block: "start" });
}

function windowMeter(f) {
  if (f.elapsed_days == null || f.return_window_days == null) {
    return `<div class="meter meter-unknown"><div class="meter-label"><span>Return window <b>${f.return_window_days ?? "?"} days</b></span><span>elapsed days unknown</span></div><div class="meter-track"><div class="meter-fill" style="width:100%"></div></div></div>`;
  }
  const lim = f.return_window_days, el = f.elapsed_days;
  const scale = Math.max(lim * 1.25, el + 2);
  const pct = Math.max(0, Math.min(100, (el / scale) * 100));
  const limPct = (lim / scale) * 100;
  const cls = el > lim ? "over" : el === lim ? "edge" : "in";
  const note = el > lim ? `${el - lim} day${el - lim === 1 ? "" : "s"} past the limit`
    : el === lim ? "exactly on the last eligible day" : `${lim - el} day${lim - el === 1 ? "" : "s"} to spare`;
  return `<div class="meter meter-${cls}">
    <div class="meter-label"><span><b>${el}</b> of <b>${lim}</b> days used</span><span>${note}</span></div>
    <div class="meter-track"><div class="meter-fill" style="width:${pct}%"></div><div class="meter-limit" style="left:${limPct}%"><span>limit</span></div></div>
  </div>`;
}

function renderHero({ result, draft, case: c }) {
  const s = STATUS[result.status];
  const f = result.facts_used;
  $("hero").className = `hero hero-${result.status}`;
  $("hero").innerHTML = `
    <div class="hero-main">
      <div class="hero-icon">${s.icon}</div>
      <div class="hero-text">
        <div class="hero-kicker">Rule-based recommendation · <code>${esc(result.reason_code)}</code></div>
        <h2>${s.title}</h2>
        <p>${esc(draft.canonical_sentence)}</p>
      </div>
    </div>
    <div class="hero-stats">
      <div class="stat"><span>Policy</span><b>${esc(result.policy_version ?? "none matched")}</b></div>
      <div class="stat"><span>Request time used</span><b>${esc(f.case_received_local_date)}</b><em>${c.source === "submitted" ? "server receipt" : "synthetic"}</em></div>
      <div class="stat"><span>Delivered</span><b>${f.actual_delivery_date ? esc(f.actual_delivery_date.slice(0, 10)) : "unknown"}</b></div>
      <div class="stat"><span>Case</span><b>${esc(c.case_id)}</b></div>
    </div>
    ${windowMeter(f)}`;
}

function renderFacts({ order, order_missing }) {
  const cats = [...new Set(order.items.map((i) => {
    if (!i.category_pt) return MISSING;
    return i.category_en ? `<span class="chip">${esc(i.category_en)}</span>`
      : `<span class="chip">${esc(i.category_pt)}</span> <span class="chip chip-grey">untranslated</span>`;
  }))];
  const total = order.items.reduce((a, i) => a + i.price, 0);
  const rows = [
    ["Order", `<code class="oid">${esc(order.order_id)}</code>`],
    ["Status", `<span class="chip chip-grey">${esc(order.order_status)}</span>`],
    ["Purchased", fmt(order.purchase_timestamp)],
    ["Delivered (actual)", fmt(order.delivered_customer_date)],
    ["Estimated delivery", fmt(order.estimated_delivery_date)],
    ["Category", cats.length ? cats.join(" ") : MISSING],
    ["Items", `${order.items.length} item${order.items.length === 1 ? "" : "s"} · R$ ${total.toFixed(2)}`],
    ["Customer state", order.customer_state ? esc(order.customer_state) : MISSING],
    ["Region", `${esc(order.region)} <span class="chip chip-grey" title="Source-level assumption, not a CSV column">assumed</span>`],
    ["Channel", `${esc(order.channel)} <span class="chip chip-grey" title="Source-level assumption, not a CSV column">assumed</span>`],
  ];
  $("facts-badge").innerHTML = order_missing.length
    ? `<span class="chip chip-red">${order_missing.length} missing</span>` : `<span class="chip chip-green">complete</span>`;
  const warn = order_missing.length
    ? `<div class="alert alert-warn">Missing data: <b>${order_missing.map(human).join(", ")}</b></div>` : "";
  $("facts").innerHTML = warn + `<dl class="facts">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join("")}</dl>`;
}

function renderTrace({ result }) {
  const f = result.facts_used;
  const steps = result.trace.map((t) => `
    <li class="tl tl-${esc(t.outcome)}">
      <span class="tl-dot">${TRACE_ICON[t.outcome] || ""}</span>
      <div><b>${human(t.check)}</b><p>${esc(t.detail)}</p></div>
    </li>`).join("");
  const kv = [
    ["Elapsed", f.elapsed_days != null ? `${f.elapsed_days} days` : "unknown"],
    ["Limit", f.return_window_days != null ? `${f.return_window_days} days` : "n/a"],
    ["Item exception", f.exception_result ?? "not evaluated"],
    ["Evidence", `${String(f.evidence_status).replace(/_/g, " ")}${f.required_evidence ? ` (needs ${String(f.required_evidence).replace(/_/g, " ")})` : ""}`],
  ];
  $("trace").innerHTML = `<ol class="timeline">${steps}</ol>
    <div class="kv">${kv.map(([k, v]) => `<div><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>`;
}

function renderPolicy({ policy, clauses, result }) {
  if (!policy) {
    $("policy").innerHTML = '<div class="alert alert-warn">No single policy version matched this order, so it goes to manual review.</div>';
    return;
  }
  $("policy").innerHTML = `
    <div class="policy-head">
      <b>${esc(policy.version_id)}</b>
      <span class="muted small">${esc(policy.region)} · ${esc(policy.channel)} · purchases ${esc(policy.effective_from)} → ${esc(policy.effective_to)} (excl.) · ${policy.return_window_days}-day window</span>
    </div>
    ${clauses.map((c) => `<blockquote class="clause"><cite><span class="cite-id">${esc(c.clause_id)}</span>${esc(c.title)}</cite>${esc(c.text)}</blockquote>`).join("")}
    <p class="muted small">Cited by the rule engine: ${result.clause_ids.map((x) => `<code>${esc(x)}</code>`).join(" ")}</p>`;
}

function renderReply({ draft, result }) {
  const ai = draft.source === "llm";
  $("draft-source").innerHTML = `<span class="dot ${ai ? "dot-indigo" : "dot-amber"}"></span>${esc(draft.source_label)}`;
  $("draft-source").className = "source " + (ai ? "src-llm" : "src-template");
  $("reply").value = draft.reply;
  setRadio("final_status", result.status);
  document.querySelectorAll("#decision .seg-opt").forEach((l) =>
    l.classList.toggle("is-rec", l.querySelector("input").value === result.status));
  $("override_reason").value = "";
  syncOverride();
}

function syncOverride() {
  if (!current) return;
  const changed = radio("final_status") !== current.result.status;
  $("override-wrap").hidden = !changed;
  $("save-btn").textContent = changed ? "Save review with override" : "Approve review";
  $("save-btn").classList.toggle("btn-warn", changed);
}
$("decision").addEventListener("change", syncOverride);

$("copy-btn").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("reply").value); toast("Reply copied to clipboard"); }
  catch { toast("Copy failed. Select the text manually.", "error"); }
});

$("save-btn").addEventListener("click", async () => {
  if (!current) return;
  const finalStatus = radio("final_status");
  const changed = finalStatus !== current.result.status;
  const reason = $("override_reason").value.trim();
  if (changed && !reason) {
    $("override_reason").focus();
    $("override_reason").classList.add("shake");
    setTimeout(() => $("override_reason").classList.remove("shake"), 500);
    toast("Add a reason for the override before saving", "error");
    return;
  }
  const btn = $("save-btn");
  btn.disabled = true;
  try {
    const out = await api(`/api/cases/${encodeURIComponent(current.case.case_id)}/reviews`, {
      method: "POST",
      body: JSON.stringify({
        final_status: finalStatus,
        override_reason: changed ? reason : null,
        draft_reply: current.draft.reply,
        draft_source: current.draft.source,
        final_reply: $("reply").value,
      }),
    });
    toast(`Review #${out.saved.review_id} saved. No refund executed, no reply sent.`);
    renderAudit(out.reviews, out.saved.review_id);
  } catch (err) { toast(err.message, "error"); }
  finally { btn.disabled = false; }
});

function renderAudit(reviews, highlight) {
  if (!reviews || !reviews.length) {
    $("audit").innerHTML = '<p class="muted small">No reviews saved for this case yet.</p>';
    return;
  }
  $("audit").innerHTML = `<ul class="audit">${reviews.map((r) => `
    <li class="${r.is_override ? "ov" : ""} ${r.review_id === highlight ? "new" : ""}">
      <div class="audit-top">
        <b>#${r.review_id}</b>
        <span class="chip chip-${r.is_override ? "amber" : "green"}">${r.is_override ? "override" : "approved"}</span>
        <span class="muted small">${esc(r.reviewed_at.replace("T", " ").replace("+00:00", " UTC"))}</span>
      </div>
      <div class="audit-flow"><span class="st st-${esc(r.original_status)}">${human(r.original_status)}</span>
        ${r.is_override ? `<span class="arrow">→</span><span class="st st-${esc(r.final_status)}">${human(r.final_status)}</span>` : ""}
      </div>
      ${r.override_reason ? `<p class="audit-reason">“${esc(r.override_reason)}”</p>` : ""}
      <p class="muted small">Reply ${r.reply_edited ? "edited" : "as drafted"} · ${r.draft_source === "llm" ? "AI draft" : "template"}</p>
    </li>`).join("")}</ul>`;
}

// ---------- init ----------
setMode();
const deepLink = new URLSearchParams(location.search).get("case");  // /?case=C04
if (deepLink && document.querySelector(`.sample[data-case="${CSS.escape(deepLink)}"]`)) loadSample(deepLink);
