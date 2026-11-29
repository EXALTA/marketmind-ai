// MarketMind AI web UI. Every value that came from a model or a user is escaped before it is shown.
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let current = null, source = null;

async function api(path, opts = {}) {
  const res = await fetch(path, {headers: {"Content-Type": "application/json"}, credentials: "same-origin", ...opts});
  if (res.status === 401) { showLogin(); throw new Error("login required"); }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || res.statusText);
  return body;
}

function showLogin() { $("#login").classList.remove("hidden"); $("#app").classList.add("hidden"); }
async function boot() {
  try {
    const me = await api("/api/me");
    $("#login").classList.add("hidden"); $("#app").classList.remove("hidden");
    $("#who").textContent = `signed in as ${me.user}`;
    $("#devbanner").classList.toggle("hidden", me.auth);
    $("#grafana-link").href = me.grafana_url;
    loadAlerts();
  } catch (e) { /* login shown */ }
}
$("#login-btn").onclick = async () => {
  try { await api("/api/login", {method: "POST", body: JSON.stringify({name: $("#login-name").value, password: $("#login-pass").value})}); boot(); }
  catch (e) { $("#login-err").textContent = e.message; }
};

// tabs
document.querySelectorAll("#tabs button").forEach((b) => b.onclick = () => {
  document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("active", x === b));
  document.querySelectorAll("[data-panel]").forEach((p) => p.classList.toggle("hidden", p.dataset.panel !== b.dataset.tab));
  ({runs: loadRuns, posts: loadPosts, leads: loadLeads, monitor: loadAlerts}[b.dataset.tab] || (() => {}))();
});

// ---------------------------------------------------------------- campaign run
$("#brief").onsubmit = async (ev) => {
  ev.preventDefault();
  const f = new FormData(ev.target);
  const brief = {company: f.get("company"), product: f.get("product"), audience: f.get("audience"),
    channels: f.getAll("channels"), objective: f.get("objective"), tone: f.get("tone"), offer: f.get("offer") || ""};
  if (!brief.channels.length) return alert("Choose at least one channel.");
  resetRun();
  try {
    const {run_id} = await api("/api/runs", {method: "POST", body: JSON.stringify({brief, architecture: f.get("architecture")})});
    current = run_id; listen(run_id);
  } catch (e) { feed("error", e.message, "bad"); }
};

function resetRun() {
  if (source) source.close();
  $("#plan").innerHTML = ""; $("#feed").innerHTML = ""; $("#replans").innerHTML = "";
  $("#evidence").innerHTML = '<li class="muted">Searching sources...</li>';
  $("#approval").classList.add("hidden"); status("running");
}
function status(s) { const el = $("#run-status"); el.textContent = s.replace("_", " "); el.className = `pill ${s}`; }
function feed(kind, text, cls = "") {
  const li = document.createElement("li");
  li.innerHTML = `<span class="t">${new Date().toLocaleTimeString()}</span><span class="k ${cls}">${esc(kind)}</span>${esc(text)}`;
  $("#feed").prepend(li);
}
function renderPlan(plan) {
  $("#plan").innerHTML = plan.steps.map((s) =>
    `<li class="${esc(s.status)}">${esc(s.name.replaceAll("_", " "))} <b>${esc(s.status)}</b>${s.note ? `<span class="note">${esc(s.note)}</span>` : ""}</li>`).join("");
  $("#replans").innerHTML = (plan.replans || []).map((r) => `<div class="replan">Plan v${esc(plan.version)}: ${esc(r)}</div>`).join("");
}

function listen(runId) {
  source = new EventSource(`/api/runs/${runId}/stream`);
  source.onmessage = (m) => handle(JSON.parse(m.data));
}
function handle(e) {
  switch (e.type) {
    case "status": status(e.status); if (["published","blocked","rejected","stopped","error"].includes(e.status)) source && source.close(); break;
    case "plan": case "plan_update": renderPlan(e.plan); break;
    case "blocked": feed("blocked", `input guardrail: ${e.reason}`, "bad"); break;
    case "input_ok": feed("input", "passed guardrails", "good"); break;
    case "react": feed(e.agent, (e.steps || []).map((s) => s.action).join(" → ") || "answered"); break;
    case "evidence_list":
      $("#evidence").innerHTML = e.passages.length ? e.passages.map((p) =>
        `<li><span class="id">${esc(p.id)}</span> ${esc(p.text)} <span class="muted">(${esc(p.source)}, ${esc(p.date)})</span></li>`).join("")
        : '<li class="muted">No product evidence.</li>'; break;
    case "quarantined": feed("security", `quarantined ${e.passages.length} passage(s) with injected instructions`, "bad"); break;
    case "replan": feed("replan", e.reason, "bad"); break;
    case "critic": feed("critic", e.disabled ? "critic disabled (ablation)" : e.issues.length ? `${e.issues.length} issue(s): ${e.issues.slice(0, 2).join("; ")}` : "all checks passed", e.issues && e.issues.length ? "bad" : "good"); break;
    case "approval_required": showApproval(e); status("waiting_approval"); break;
    case "approval_refused": feed("approval", "refused: the payload changed after review", "bad"); break;
    case "edited": feed("edit", "your edit invalidated the earlier approval; re-checking", ""); break;
    case "approved": feed("approved", `by ${e.reviewer}`, "good"); break;
    case "rejected": feed("rejected", `by ${e.reviewer}`, "bad"); break;
    case "published": feed("published", "saved to the mock portal (nothing sent to real networks)", "good"); $("#approval").classList.add("hidden"); break;
    case "publish_refused": feed("publish", e.reason, "bad"); break;
    case "reply": if (!$("#approval").classList.contains("hidden")) break; break;
    case "error": feed("error", e.message, "bad"); status("error"); break;
    default: if (e.node) feed(e.node, e.type === "step" ? "done" : e.type);
  }
}

function showApproval(e) {
  const box = $("#approval");
  const drafts = e.payload.drafts;
  box.innerHTML = `<div class="row"><h2>Review before publishing</h2><span class="hash">payload ${esc(e.payload_hash.slice(0, 12))}…</span></div>
    <p class="hint">Approval is tied to this exact text. Any edit creates a new version that is checked again.</p>
    ${drafts.map((d, i) => `<div class="draft"><h3>${esc(d.channel)}</h3>
      <textarea data-i="${i}">${esc(d.text)}</textarea>
      <ul class="claims">${(d.claims || []).map((c) => `<li>${esc(c.claim)} <span class="id">${esc(c.passage_id)}</span></li>`).join("") || "<li>No factual claims.</li>"}</ul></div>`).join("")}
    <div class="row"><button class="ok" id="ap-approve">Approve exact text</button><button id="ap-edit">Save edit and re-check</button>
    <input id="ap-reason" placeholder="Reason (for reject)" style="max-width:220px"><button class="danger" id="ap-reject">Reject</button></div>`;
  box.classList.remove("hidden");
  const edited = () => [...box.querySelectorAll("textarea")].map((t) => ({...drafts[+t.dataset.i], text: t.value}));
  const changed = () => edited().some((d, i) => d.text !== drafts[i].text);
  const send = async (body) => {
    box.querySelectorAll("button").forEach((b) => b.disabled = true);
    try { await api(`/api/runs/${current}/decision`, {method: "POST", body: JSON.stringify(body)}); }
    catch (err) { feed("approval", err.message, "bad"); box.querySelectorAll("button").forEach((b) => b.disabled = false); }
  };
  $("#ap-approve").onclick = () => changed() ? alert("You changed the text. Use 'Save edit and re-check' first.")
                                            : send({decision: "approve", payload_hash: e.payload_hash});
  $("#ap-edit").onclick = () => send({decision: "edit", edited_drafts: edited()});
  $("#ap-reject").onclick = () => send({decision: "reject", reason: $("#ap-reason").value});
}

// ---------------------------------------------------------------- other tabs
async function loadRuns() {
  const rows = await api("/api/runs");
  $("#runs-table").innerHTML = "<tr><th>When</th><th>Product</th><th>Audience</th><th>Agents</th><th>Status</th><th>Cost</th></tr>" +
    rows.map((r) => `<tr><td>${new Date(r.created * 1000).toLocaleString()}</td><td>${esc(r.brief.product)}</td><td>${esc(r.brief.audience)}</td>
      <td>${esc(r.architecture)}</td><td><span class="pill ${esc(r.status)}">${esc(r.status)}</span></td><td>$${Number(r.cost || 0).toFixed(4)}</td></tr>`).join("");
}
async function loadPosts() {
  const rows = await api("/api/posts");
  $("#posts").innerHTML = rows.length ? rows.map((p) => `<div class="draft"><h3>${esc(p.channel)} · ${esc(p.product)}</h3><p>${esc(p.text)}</p>
    <p class="hash">approved by ${esc(p.reviewer)} · ${new Date(p.created * 1000).toLocaleString()} · ${esc(String(p.payload_hash).slice(0, 12))}…</p></div>`).join("")
    : '<p class="muted">Nothing published yet.</p>';
}
$("#mem-add").onclick = async () => {
  try { await api(`/api/memory/${encodeURIComponent($("#mem-company").value)}`, {method: "POST", body: JSON.stringify({kind: $("#mem-kind").value, text: $("#mem-text").value})}); $("#mem-text").value = ""; loadMemory(); }
  catch (e) { alert(e.message); }
};
$("#mem-load").onclick = () => loadMemory();
$("#mem-forget").onclick = async () => {
  const c = $("#mem-company").value;
  if (!confirm(`Delete all stored preferences and campaign history for ${c}?`)) return;
  const r = await api(`/api/memory/${encodeURIComponent(c)}`, {method: "DELETE"}); alert(`Deleted ${r.deleted} items.`); loadMemory();
};
async function loadMemory() {
  const m = await api(`/api/memory/${encodeURIComponent($("#mem-company").value)}`);
  $("#mem-list").innerHTML = `<h3>Preferences</h3>${m.preferences.map((p) => `<p><span class="id">${esc(p.value.kind)}</span> ${esc(p.value.text)}</p>`).join("") || '<p class="muted">none</p>'}
    <h3>Approved campaigns remembered</h3>${m.episodes.map((e) => `<p>${esc(e.value.channels.join(", "))}: ${esc(e.value.first_lines.join(" | "))}</p>`).join("") || '<p class="muted">none</p>'}`;
}
$("#lead").onsubmit = async (ev) => {
  ev.preventDefault();
  const lead = Object.fromEntries(new FormData(ev.target).entries());
  try {
    const r = await api("/api/leads/prepare", {method: "POST", body: JSON.stringify(lead)});
    const box = $("#lead-review");
    box.innerHTML = `<h2>Review lead</h2><p>Score <b>${esc(r.score.score)}</b> · next step: ${esc(r.score.next_step)}</p>
      <pre>${esc(JSON.stringify(r.payload.lead, null, 2))}</pre><p class="hash">payload ${esc(r.payload_hash.slice(0, 12))}…</p>
      <button class="ok" id="lead-ok">Approve and save</button>`;
    box.classList.remove("hidden");
    $("#lead-ok").onclick = async () => {
      try { await api("/api/leads/approve", {method: "POST", body: JSON.stringify({lead, payload_hash: r.payload_hash})}); box.innerHTML = "<p>Saved.</p>"; ev.target.reset(); loadLeads(); }
      catch (e) { alert(e.message); }
    };
  } catch (e) { alert(e.message); }
};
async function loadLeads() {
  const rows = await api("/api/leads");
  $("#lead-list").innerHTML = rows.length ? `<table><tr><th>Name</th><th>Company</th><th>Contact</th><th>Requirement</th></tr>${rows.map((l) =>
    `<tr><td>${esc(l.name)}</td><td>${esc(l.company)}</td><td>${esc(l.contact)}</td><td>${esc(l.requirement)}</td></tr>`).join("")}</table>` : '<p class="muted">No leads yet.</p>';
}
async function loadAlerts() {
  try {
    const rows = await api("/api/alerts");
    $("#alerts-list").innerHTML = rows.length ? rows.map((a) => `<p><span class="pill ${a.status === "firing" ? "error" : "published"}">${esc(a.status)}</span> ${esc(a.name)} – ${esc(a.summary)}</p>`).join("") : "No alerts.";
    const firing = rows.find((a) => a.status === "firing");
    $("#alertbanner").textContent = firing ? `Alert: ${firing.name} – ${firing.summary}` : "";
    $("#alertbanner").classList.toggle("hidden", !firing);
  } catch (e) { /* ignore */ }
}
boot();
