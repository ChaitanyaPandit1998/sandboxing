"use strict";
let csrf = "", busy = false, connected = false, createKey = null, commandToCopy = "", lastSessions = [], quotaLimit = 5, currentPrincipal = "local-pilot", organizationSSO = false;
const $ = (selector) => document.querySelector(selector);
const dialog = $("#details-dialog");
let renderedSessions = "";
function toast(message) { $("#toast").textContent = message; $("#toast").classList.add("visible"); setTimeout(() => $("#toast").classList.remove("visible"), 3500); }
async function api(path, body, key, retried = false) {
  const headers = {};
  const options = { credentials: "same-origin", cache: "no-store", headers };
  if (body !== undefined) {
    options.method = "POST"; options.body = JSON.stringify(body);
    headers["Content-Type"] = "application/json"; headers["X-POC-CSRF"] = csrf;
    if (key) headers["Idempotency-Key"] = key;
  }
  const response = await fetch(path, options), data = await response.json();
  if (response.status === 401 && data.error === "sso_session_required") {
    csrf = ""; window.location.assign("/login"); throw new Error("Sign in required");
  }
  if (response.status === 401 && !retried && path !== "/api/bootstrap") {
    csrf = (await api("/api/bootstrap")).csrf;
    return api(path, body, key, true);
  }
  if (!response.ok) throw new Error(data.error || "request_failed");
  return data;
}
function notice(ok, title, text) {
  connected = ok; $("#notice-title").textContent = title; $("#notice-text").textContent = text;
  $("#connection-status").textContent = ok ? "Worker connected" : "Worker unavailable";
  const indicator = $("#worker-indicator");
  indicator.dataset.state = ok ? (title === "Resident cleanup is healthy" ? "online" : "warning") : "offline";
  indicator.textContent = ok ? (indicator.dataset.state === "online" ? "Worker online" : "Cleanup warning") : "Worker offline";
  $("#create-session").disabled = busy || !ok;
}
function details(title, description, content, command = "") {
  $("#dialog-title").textContent = title; $("#dialog-description").textContent = description;
  $("#dialog-content").textContent = content; commandToCopy = command;
  $("#copy-command").hidden = !command; dialog.showModal();
}
async function action(fn) {
  if (busy) return;
  busy = true; $("#create-session").disabled = true; $("#refresh-sessions").disabled = true;
  try { await fn(); } catch (error) { toast(error.message); }
  finally { busy = false; $("#refresh-sessions").disabled = false; $("#create-session").disabled = !connected; }
}
function button(text, callback, disabled = false) {
  const element = document.createElement("button"); element.className = "text-button";
  element.textContent = text; element.disabled = disabled; element.addEventListener("click", () => action(callback)); return element;
}
const sessionActionIcons = {
  attach: {description: "Start a new Codex chat", path: "M4 5h16v14H4z M8 9l3 3-3 3m5 0h3"},
  resume: {description: "Reopen a saved Codex chat", path: "M3 4v5h5 M3 9a9 9 0 1 1 0 6 M12 7v5l3 2"},
  login: {description: "Sign in to Codex", path: "M13 4h6v16h-6 M3 12h11m-4-4 4 4-4 4"},
  inspect: {description: "View session details and events", path: "M15.5 10a5.5 5.5 0 1 1-11 0 5.5 5.5 0 0 1 11 0zm-1.6 3.9L20 20"},
  stop: {description: "Stop this sandbox and clear its sign-in; retain files and saved chats", path: "M7 7h10v10H7z"},
};
function sessionAction(icon, label, callback, disabled = false) {
  const control = button(label, callback, disabled);
  control.className = "session-icon-button";
  control.dataset.sessionAction = icon;
  control.setAttribute("aria-label", label);
  const {description, path: drawing} = sessionActionIcons[icon];
  control.setAttribute("aria-description", description);

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", drawing);
  svg.append(path);
  control.replaceChildren(svg, textNode("span", label, "session-action-label"));
  return control;
}

function render(sessions) {
  lastSessions = sessions;
  const filter = $("#session-state-filter").value;
  const visible = sessions.filter(s => filter === "all" || (filter === "active" ? ["ready", "provisioning", "stopping"].includes(s.state) : s.state === filter));
  const signature = JSON.stringify([filter, visible, quotaLimit, sessions.length, currentPrincipal, organizationSSO]);
  const active = sessions.filter(session => ["ready", "provisioning", "stopping"].includes(session.state)).length;
  $("#active-total").textContent = `${active} / ${quotaLimit}`;
  $("#session-count").textContent = String(active);
  if (signature === renderedSessions) return;
  renderedSessions = signature;
  const rows = $("#session-rows");
  const focusedAction = document.activeElement;
  const focusedRow = rows.contains(focusedAction) ? focusedAction.closest("tr") : null;
  const replacement = document.createDocumentFragment();
  $("#empty-state").hidden = visible.length !== 0;
  $("#empty-state strong").textContent = filter === "active" ? "No active sessions" : "No sessions match this view";
  $("#empty-state span").textContent = filter === "active"
    ? "Select New session to start Codex."
    : "Choose another state filter to see more sessions.";
  for (const session of [...visible].reverse()) {
    const row = document.createElement("tr");
    row.dataset.sessionId = session.id;
    const state = session.stop_reason === "expired" ? "Expired" : session.state === "ready" ? "Login-ready" : session.state;
    const expiry = session.expires ? new Date(session.expires * 1000).toLocaleString() : "No expiry (legacy)";
    const owner = textNode("td", session.owner || "local-pilot", "session-owner");
    owner.append(textNode("code", session.id.slice(0, 8)));
    const stateCell = document.createElement("td");
    const stateStyle = session.state === "ready" ? "pass" : session.state === "failed" ? "fail"
      : session.state === "provisioning" || session.state === "stopping" ? "review" : "muted-pill";
    stateCell.append(pill(state, stateStyle));
    row.append(owner, stateCell);
    for (const [label, value] of [["Runtime", session.runtime], ["Expires", expiry]]) {
      const cell = textNode("td", value);
      cell.dataset.label = label;
      row.append(cell);
    }
    const actions = document.createElement("td");
    actions.className = "session-actions";
    if (session.state === "ready" && session.owner === currentPrincipal && !organizationSSO) {
      for (const [kind, label] of [["attach", "Open Codex"], ["resume", "Resume chat"], ["login", "Login"]]) {
        const control = sessionAction(kind, label, () => {
          $("#terminal-frame").src = `/terminal.html?session=${encodeURIComponent(session.id)}&mode=${kind}`;
          $("#terminal-dialog").showModal();
        });
        if (kind === "attach") control.classList.add("session-primary");
        actions.append(control);
      }
    }
    actions.append(sessionAction("inspect", "Inspect", async () => {
      const [info, events] = await Promise.all([api(`/api/sessions/${session.id}`), api(`/api/sessions/${session.id}/events`)]);
      $("#event-output").textContent = events.map((e) => `${new Date(e.at * 1000).toLocaleString()} · ${e.action} · ${e.state}`).join("\n") || "No events.";
      details("Session details", "Current worker metadata. Login status is not inferred from the ready state.", JSON.stringify(info, null, 2));
    }));
    if (session.state !== "stopped") {
      const stop = sessionAction("stop", "Stop", () => {
        sessionToStop = session.id;
        $("#session-stop-copy").textContent = `Session ${session.id.slice(0, 8)}`;
        $("#session-stop-error").textContent = "";
        stopDialog.showModal();
      }, session.state === "stopping");
      stop.classList.add("session-stop");
      actions.append(stop);
    }
    row.append(actions);
    replacement.append(row);
  }
  rows.replaceChildren(replacement);
  if (focusedRow) {
    const row = Array.from(rows.rows).find(candidate => candidate.dataset.sessionId === focusedRow.dataset.sessionId);
    const action = row?.querySelector(`[data-session-action="${focusedAction.dataset.sessionAction}"]:enabled`);
    (action || row?.querySelector('[data-session-action="inspect"]') || $("#session-state-filter")).focus({preventScroll: true});
  }
}
let sessionRefresh = null, sessionPollingReady = false;
const sessionRefreshInterval = 5000;

function refresh({afterChange = false} = {}) {
  if (sessionRefresh) return afterChange ? sessionRefresh.then(() => refresh()) : sessionRefresh;
  sessionRefresh = loadSessions().finally(() => { sessionRefresh = null; });
  return sessionRefresh;
}

async function loadSessions() {
  try {
    const result = await api("/api/sessions"); quotaLimit = result.quota; render(result.sessions); $("#quota-label").textContent = `${result.quota} session limit · ${result.global_quota || 5} across worker`;
    const cleanup = result.cleanup;
    const resident = result.resident_cleanup;
    const healthy = resident?.active && !resident.stale && resident.last_success && !resident.error;
    const fallback = cleanup?.last_success && !cleanup.error;
    const message = healthy
      ? "The VM checks for expired sessions every 30 seconds while it is running. Legacy sessions need manual stop."
      : fallback
        ? "VM cleanup needs attention. The Mac backend is providing fallback cleanup while running. Legacy sessions need manual stop."
        : "Cleanup needs attention. Check the VM service and stop sessions manually if needed.";
    notice(true, healthy ? "Resident cleanup is healthy" : "Resident cleanup needs attention", message);
    const checkedAt = new Date().toLocaleTimeString();
    $("#session-refresh-status").textContent = `Last checked at ${checkedAt}.`;
  } catch (error) {
    renderedSessions = "";
    lastSessions = [];
    $("#session-refresh-status").textContent = "Session state unavailable. Retrying automatically.";
    if ($("#session-rows").contains(document.activeElement)) $("#session-state-filter").focus({preventScroll: true});
    $("#session-rows").replaceChildren(); $("#active-total").textContent = "—"; $("#session-count").textContent = "—";
    $("#empty-state").hidden = true; notice(false, "Worker unavailable", `Actions are disabled until the connection returns (${error.message}).`);
  }
}
$("#create-session").addEventListener("click", () => action(async () => {
  createKey ||= crypto.randomUUID();
  const session = await api("/api/sessions", { policy_id: "codex-tls-pilot-v1" }, createKey);
  createKey = null; toast(session.state === "ready" ? `Session ${session.id.slice(0, 8)} is ready for private login.` : `Request resolved to session state: ${session.state}.`); await refresh({afterChange: true});
}));
$("#refresh-sessions").addEventListener("click", () => action(async () => { await refresh(); await refreshMonitoring(); await refreshJournal(); }));
const stopDialog = $("#session-stop-dialog");
let sessionToStop = null, stopPending = false;
$("#cancel-session-stop").addEventListener("click", () => { if (!stopPending) stopDialog.close(); });
stopDialog.addEventListener("cancel", event => { if (stopPending) event.preventDefault(); });
stopDialog.addEventListener("close", () => { sessionToStop = null; });
$("#session-stop-form").addEventListener("submit", event => {
  event.preventDefault();
  if (!sessionToStop || busy || stopPending) return;
  void action(async () => {
    stopPending = true;
    $("#confirm-session-stop").disabled = true;
    $("#cancel-session-stop").disabled = true;
    $("#session-stop-error").textContent = "";
    try {
      await api(`/api/sessions/${sessionToStop}/stop`, {});
      stopDialog.close();
      toast("Session stopped. Workspace retained.");
      await refresh({afterChange: true});
    } catch (error) {
      $("#session-stop-error").textContent = `Could not stop the session (${error.message}).`;
    } finally {
      stopPending = false;
      $("#confirm-session-stop").disabled = false;
      $("#cancel-session-stop").disabled = false;
    }
  });
});
$("#close-dialog").addEventListener("click", () => dialog.close());
$("#copy-command").addEventListener("click", async () => { try { await navigator.clipboard.writeText(commandToCopy); toast("Command copied."); } catch { toast("Select the command and copy it manually."); } });
$("#date-label").textContent = new Intl.DateTimeFormat("en-IN", {dateStyle: "full", timeZone: "Asia/Kolkata"}).format(new Date()) + " · LOCAL PILOT";
(async () => {
  try { csrf = (await api("/api/bootstrap")).csrf; await refreshIdentity(); sessionPollingReady = true; await refresh(); await refreshMonitoring(); await refreshJournal(); await loadHistory(true); await refreshRules(); await refreshWorkspace(); if (location.hash === "#export-reviews") await refreshExportReviews(); }
  catch { notice(false, "Local backend unavailable", "Start scripts/serve_session_console.py and open its loopback URL."); }
})();
function refreshVisibleSessions() {
  if (sessionPollingReady && csrf && !busy && !document.hidden) void refresh();
}
setInterval(refreshVisibleSessions, sessionRefreshInterval);
document.addEventListener("visibilitychange", refreshVisibleSessions);

let monitorBusy = false, signals = [], approvedHosts = [];
const controlNames = ["Runtime", "Non-root user", "Read-only root", "No new privileges", "Dropped capabilities", "Resource limits", "Internal agent network", "Workspace / CA mount boundary", "Gateway domain configuration"];
function textNode(tag, text, className = "") {
  const node = document.createElement(tag); node.textContent = text; if (className) node.className = className; return node;
}
function pill(text, status = "") { return textNode("span", text, `status-pill ${status}`); }
function renderMonitoring(data) {
  $("#sample-time").textContent = `Sampled ${new Date(data.sampled_at * 1000).toLocaleTimeString()} · refreshes every 30s`;
  const sessions = data.sessions, unavailable = sessions.filter(s => s.error).length;
  $("#monitor-status").textContent = sessions.length
    ? `${sessions.length} active session(s) sampled. ${unavailable} incomplete sample(s). Configuration checks do not replace behavior or bypass testing.`
    : "No active sessions to inspect. Policy checks and utilization are unmeasured until a session is running. Recorded validation results remain available below.";
  $("#policy-rows").replaceChildren();
  let passed = 0, failed = 0;
  for (const name of controlNames) {
    const checks = sessions.map(s => s.checks.find(c => c.name === name));
    const failures = checks.filter(c => c?.status === "fail").length;
    const good = checks.filter(c => c?.status === "pass").length;
    const complete = sessions.length > 0 && checks.every(Boolean);
    if (failures) failed++; else if (complete) passed++;
    const row = document.createElement("tr"); row.append(textNode("td", name));
    const cell = document.createElement("td"); cell.append(pill(failures ? `${failures} failed` : complete ? "Passing" : "Unmeasured", failures ? "fail" : complete ? "pass" : "muted-pill")); row.append(cell);
    row.append(textNode("td", sessions.length ? `${good}/${sessions.length} sessions verified` : "No active session")); $("#policy-rows").append(row);
  }
  $("#policy-total").textContent = `${passed}/9 passing · ${failed} failing · ${9 - passed - failed} unmeasured`;
  $("#telemetry-rows").replaceChildren();
  for (const session of sessions) {
    const row = document.createElement("tr"), stats = session.telemetry, egress = session.egress?.counts;
    const percent = value => Number.isFinite(value) ? `${value.toFixed(1)}%` : "Unavailable";
    for (const value of [session.id.slice(0, 8), percent(stats?.cpu_percent), percent(stats?.memory_percent), stats?.pids ?? "Unavailable", egress ? `${egress.allow} allowed · ${egress.deny} denied` : "Unavailable"]) row.append(textNode("td", String(value)));
    $("#telemetry-rows").append(row);
  }
  if (!sessions.length) { const row = document.createElement("tr"), cell = textNode("td", "No active agent containers to sample."); cell.colSpan = 5; row.append(cell); $("#telemetry-rows").append(row); }
  signals = data.signals; renderSignals();
  approvedHosts = data.allowed_hosts; $("#allowed-hosts").replaceChildren(...approvedHosts.map(host => textNode("li", host)));
  $("#timing-bars").replaceChildren();
  if (!data.recorded_timings.length) $("#timing-bars").textContent = "No recorded measurements available.";
  const max = Math.max(1, ...data.recorded_timings.map(v => v.seconds));
  for (const metric of data.recorded_timings) {
    const row = textNode("div", "", "timing-row"), progress = document.createElement("progress");
    progress.max = max; progress.value = metric.seconds; progress.setAttribute("aria-label", `${metric.label}: ${metric.seconds.toFixed(2)} seconds`);
    row.append(textNode("span", metric.label), progress, textNode("strong", `${metric.seconds.toFixed(2)}s`)); $("#timing-bars").append(row);
  }
}
function renderSignals() {
  const filter = $("#signal-filter").value, visible = signals.filter(s => filter === "all" || s.kind === filter);
  $("#signal-total").textContent = `${signals.length} review signals`;
  $("#signal-list").replaceChildren();
  const labels = { policy_drift: "Policy configuration drift", egress_denied: "Egress policy denial", lifecycle_failure: "Worker lifecycle failure" };
  for (const signal of visible) {
    const row = textNode("div", "", "signal-row"), copy = document.createElement("div");
    copy.append(textNode("strong", `${labels[signal.kind] || "Review signal"} · ${signal.session_id.slice(0, 8)}`), textNode("p", signal.detail));
    if (signal.at) copy.append(textNode("small", new Date(signal.at * 1000).toLocaleString()));
    row.append(pill(signal.severity === "high" ? "High" : "Review", signal.severity === "high" ? "fail" : "review"), copy); $("#signal-list").append(row);
  }
  if (!visible.length) $("#signal-list").append(textNode("div", "No matching signals in the sampled data. This does not establish that no suspicious activity occurred.", "signal-empty"));
}
async function refreshMonitoring() {
  if (monitorBusy) return; monitorBusy = true;
  try { renderMonitoring(await api("/api/monitor")); }
  catch { $("#monitor-status").textContent = "Monitoring unavailable. Any previous sample below is stale; no current policy or telemetry assurance is available."; $("#sample-time").textContent = "Sample unavailable / stale"; $("#policy-total").textContent = "Current checks unavailable"; }
  finally { monitorBusy = false; }
}
$("#signal-filter").addEventListener("change", renderSignals);
$("#domain-form").addEventListener("submit", event => {
  event.preventDefault(); const host = $("#domain-input").value.trim().toLowerCase().replace(/\.+$/, "");
  if (!approvedHosts.length) { $("#domain-result").textContent = "Load the policy before checking a hostname."; return; }
  const valid = host.length <= 253 && host.split(".").every(label => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label));
  $("#domain-result").textContent = !valid ? "Enter a hostname only, without a URL scheme, port or path." : approvedHosts.includes(host) ? `${host}: allowed by the HTTPS hostname policy (port 443). This does not guarantee endpoint access.` : `${host}: blocked by the default-deny policy. IP literals and unapproved subdomains are not allowed.`;
});
const consoleViews = {
  overview: "Overview", sessions: "Sessions", workspace: "Workspace storage", "export-reviews": "Export reviews",
  activity: "Lifecycle events", policy: "Policy checks", telemetry: "Telemetry",
  security: "Suspicious activity", domains: "Allowed & blocked sites", alerts: "Alerts",
  history: "Event history", "alert-rules": "Detection rules",
};
function updateNavigation() {
  const requested = location.hash.slice(1);
  const view = Object.hasOwn(consoleViews, requested) ? requested : "overview";
  for (const section of document.querySelectorAll(".content > section")) {
    const routes = section.dataset.consoleView || section.id;
    section.hidden = !routes.split(" ").includes(view);
  }
  for (const link of document.querySelectorAll('nav a[href^="#"]')) {
    const active = link.hash === `#${view}`;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  $("#view-label").textContent = consoleViews[view];
  $("#mobile-view").value = view;
  if (view === "sessions" || view === "overview") refreshVisibleSessions();
  if (view === "workspace" && csrf) refreshWorkspace();
  if (view === "export-reviews" && csrf) refreshExportReviews();
}
$("#mobile-view").addEventListener("change", event => { location.hash = event.target.value; });
$(".skip-link").addEventListener("click", event => {
  event.preventDefault();
  $("#main-content").focus();
});
window.addEventListener("hashchange", updateNavigation); updateNavigation();
setInterval(() => { if (csrf && !busy) refreshMonitoring(); }, 30000);

$("#session-state-filter").addEventListener("change", () => render(lastSessions));

let storedAlerts = [], journalBusy = false, historyBusy = false, historyBefore = null, storedHistory = [];
const kindLabels = {lifecycle:"Lifecycle", lifecycle_failure:"Worker failure", egress_denied:"Egress denied", policy_drift:"Policy drift", egress_burst:"Repeated egress denials", resource_pressure:"Resource pressure", sample_unavailable:"Incomplete samples", collector_gap:"Collector gap"};
function renderAlerts() {
  const filter = $("#alert-state").value;
  const visible = storedAlerts.filter(a => filter === "all" || (filter === "active" ? a.status !== "resolved" : a.status === filter));
  $("#alert-list").replaceChildren();
  for (const alert of visible) {
    const row = textNode("div", "", "signal-row"), copy = textNode("div", "", "alert-copy");
    copy.append(textNode("strong", `${kindLabels[alert.kind]} · ${alert.scope === "worker" ? "Worker collector" : alert.session_id.slice(0, 8)}`), textNode("p", alert.detail));
    copy.append(textNode("small", `${alert.event_count} distinct event(s) · last seen ${new Date(alert.last_seen*1000).toLocaleString()} · latest evidence: ${alert.rules_version || "legacy-observation-v0"}`));
    const actions = textNode("div", "", "alert-buttons");
    for (const operation of ["acknowledge", "resolve"]) actions.append(button(operation === "acknowledge" ? "Acknowledge" : "Resolve", async () => {
      await api(`/api/alerts/${alert.id}/${operation}`, {});
      toast(operation === "acknowledge" ? "Alert acknowledged." : "Alert resolved. New evidence may reopen it."); await refreshJournal();
    }, alert.status === "resolved" || (operation === "acknowledge" && alert.status === "acknowledged")));
    const guide = document.createElement("details"); guide.className = "review-guide"; guide.append(textNode("summary","Current trigger & review guidance"),textNode("p",alert.trigger),textNode("p",alert.review)); copy.append(guide);
    copy.append(actions); row.append(pill(alert.status, alert.status === "resolved" ? "muted-pill" : alert.severity === "high" ? "fail" : "review"), copy);
    $("#alert-list").append(row);
  }
  if (!visible.length) $("#alert-list").append(textNode("div", "No alerts match this view. This does not establish that no suspicious activity occurred.", "signal-empty"));
}
async function refreshJournal() {
  if (journalBusy) return; journalBusy = true;
  try {
    const data = await api("/api/alerts"); storedAlerts = data.alerts; renderAlerts();
    $("#alert-counts").textContent = `${data.counts.open} open · ${data.counts.acknowledged} acknowledged · ${data.counts.resolved} resolved`;
    const age = Date.now()/1000 - data.last_collection;
    const recent = data.last_collection && age >= 0 && age < 90;
    $("#collector-status").textContent = data.last_collection
      ? `Last resident collection: ${new Date(data.last_collection*1000).toLocaleString()}. ${recent ? "Recent" : "Stale; check the VM service"}. ${data.collection_errors === null ? "Worker-wide error count restricted to operators" : data.collection_errors + " incomplete session sample(s)"}. Latest 100 alerts shown; counts cover all retained alerts.`
      : "No resident collection recorded yet. Local history collection requires the VM service; this browser does not collect events.";
    $("#alert-audit").replaceChildren();
    for (const entry of data.audit) $("#alert-audit").append(textNode("div", `${new Date(entry.at*1000).toLocaleString()} · ${entry.action} · ${entry.actor} · alert ${entry.alert_id.slice(0,8)}`, "audit-row"));
    if (!data.audit.length) $("#alert-audit").append(textNode("div", "No alert actions recorded.", "signal-empty"));
  } catch { $("#collector-status").textContent = "Alert service unavailable. Any displayed alerts are stale."; }
  finally { journalBusy = false; }
}
async function loadHistory(reset = true) {
  if (historyBusy) return; historyBusy = true;
  $("#history-kind").disabled = true; $("#history-load").disabled = true; $("#history-refresh").disabled = true;
  try {
    const query = new URLSearchParams(), kind = $("#history-kind").value;
    if (kind) query.set("kind",kind);
    if (!reset && historyBefore) query.set("before",String(historyBefore));
    const data = await api(`/api/security-events${query.size ? "?"+query : ""}`);
    storedHistory = reset ? data.events : [...storedHistory,...data.events]; historyBefore = data.next_before;
    $("#history-rows").replaceChildren();
    for (const entry of storedHistory) {
      const row = document.createElement("tr");
      for (const value of [new Date(entry.observed_at*1000).toLocaleString(), kindLabels[entry.kind], entry.kind === "collector_gap" ? "Worker collector" : entry.session_id.slice(0,8),entry.detail]) row.append(textNode("td",value));
      $("#history-rows").append(row);
    }
    if (!storedHistory.length) { const row = document.createElement("tr"), cell = textNode("td","No retained events match this filter."); cell.colSpan = 4; row.append(cell); $("#history-rows").append(row); }
    $("#history-count").textContent = `${storedHistory.length} records shown${storedHistory.length >= 500 ? "; reload newest or narrow the filter" : ""}`;
    $("#history-load").hidden = !historyBefore || storedHistory.length >= 500;
  } catch { $("#history-count").textContent = "History unavailable; previous records may be stale."; }
  finally { historyBusy = false; $("#history-kind").disabled = false; $("#history-load").disabled = false; $("#history-refresh").disabled = false; }
}
$("#alert-state").addEventListener("change",renderAlerts);
$("#refresh-alerts").addEventListener("click",()=>action(refreshJournal));
$("#history-kind").addEventListener("change",()=>loadHistory(true));
$("#history-load").addEventListener("click",()=>loadHistory(false));
$("#history-refresh").addEventListener("click",()=>loadHistory(true));
setInterval(()=>{ if(csrf && !busy) refreshJournal(); },30000);

async function refreshRules() {
  try {
    const data = await api("/api/alert-rules");
    $("#rules-version").textContent = data.version + " · review only";
    $("#rules-scope").textContent = data.observation_scope + " Changes are deployed through reviewed source; policy and resource limits remain unchanged.";
    $("#rules-list").replaceChildren();
    for (const rule of data.rules) {
      const card = textNode("article","","monitor-card rule-card");
      card.append(pill(rule.severity === "high" ? "High priority" : "Review",rule.severity === "high" ? "fail" : "review"),textNode("h3",rule.name),textNode("p",rule.trigger),textNode("strong","Review criteria"),textNode("p",rule.review));
      $("#rules-list").append(card);
    }
  } catch { $("#rules-version").textContent = "Rules unavailable"; $("#rules-scope").textContent = "Cannot load the active worker rule version; previous content may be stale."; }
}

async function refreshIdentity() {
  try {
    const identity = await api("/api/identity"); currentPrincipal = identity.principal; organizationSSO = identity.organization_sso;
    $("#sign-out").hidden = !organizationSSO;
    $("#identity-name").textContent = identity.principal; $("#identity-role").textContent = identity.role + (organizationSSO ? " · Okta OIDC" : " · local binding");
    $("#identity-summary").textContent = `${identity.principal} · ${identity.role}`;
    $("#identity-scope").textContent = organizationSSO ? "Authenticated Okta identity. Loopback pilot; remote deployment and browser terminal relay remain pending." : "Trusted local identity binding. Organization SSO is not connected; do not expose to untrusted users.";
  } catch { $("#identity-scope").textContent = "Identity metadata unavailable. This remains a trusted local pilot."; }
}

$("#sign-out").addEventListener("click", () => action(async () => { await api("/auth/logout", {}); csrf = ""; window.location.assign("/login"); }));

const terminalDialog = $("#terminal-dialog");
const terminalSizeToggle = $("#toggle-terminal-size");
terminalSizeToggle.addEventListener("click", () => {
  const expanded = terminalDialog.classList.toggle("terminal-expanded");
  terminalSizeToggle.textContent = expanded ? "Restore size" : "Enlarge";
});
$("#close-terminal").addEventListener("click", () => terminalDialog.close());
terminalDialog.addEventListener("close", () => {
  $("#terminal-frame").src = "about:blank";
  terminalDialog.classList.remove("terminal-expanded");
  terminalSizeToggle.textContent = "Enlarge";
});

let workspaceBusy = false;
function storageSize(bytes) {
  return Number.isSafeInteger(bytes) && bytes >= 0 ? `${(bytes / 1024**3).toFixed(3)} GiB (${bytes.toLocaleString()} bytes)` : "Unknown";
}
async function refreshWorkspace() {
  if (workspaceBusy) return;
  workspaceBusy = true;
  $("#refresh-workspace").disabled = true;
  $("#workspace-status").textContent = "Measuring workspace metadata…";
  try {
    const data = await api("/api/workspace");
    const enforced = data.hard_quota_enforced;
    $("#workspace-usage").textContent = storageSize(data.allocated_bytes);
    $("#workspace-budget").textContent = enforced ? storageSize(data.quota_bytes) : storageSize(data.budget_bytes);
    const badge = $("#workspace-quota-badge");
    badge.textContent = enforced ? "Enforced quota" : "Advisory budget";
    badge.className = `status-pill ${enforced ? "pass" : "review"}`;
    const hasQuotaUsage = enforced && Number.isFinite(data.quota_used_bytes) && data.quota_bytes > 0;
    $("#workspace-meter-wrap").hidden = !hasQuotaUsage;
    if (hasQuotaUsage) {
      $("#workspace-meter").value = Math.min(1, Math.max(0, data.quota_used_bytes / data.quota_bytes));
      $("#workspace-meter-caption").textContent = `${storageSize(data.quota_remaining_bytes)} remaining`;
    }
    $("#workspace-quota-note").textContent = enforced
      ? "Quota accounting includes filesystem blocks and can differ from the readable-file sample."
      : "Storage usage is reported for reference.";
    $("#workspace-active").textContent = String(data.active_sessions);
    $("#workspace-deletion-history").textContent = (data.deletion_history || []).map(item => `${item.outcome} · ${new Date(item.at*1000).toLocaleString()}`).join("; ") || "No recorded deletion attempts";
    $("#workspace-status").textContent = data.state === "not_created"
      ? `No workspace created for ${data.owner}. Create a session to provision one.`
      : data.measurement_status !== "measured"
        ? `Workspace retained for ${data.owner}. Usage is incomplete; budget status is unknown.`
        : `Workspace retained for ${data.owner} · ${data.over_budget ? "Over the reporting budget" : "Within the reporting budget"} · sampled ${new Date(data.sampled_at*1000).toLocaleString()}.`;
  } catch {
    $("#workspace-meter-wrap").hidden = true;
    $("#workspace-quota-badge").textContent = "Unavailable";
    $("#workspace-quota-badge").className = "status-pill review";
    $("#workspace-usage").textContent = "Unknown";
    $("#workspace-active").textContent = "Unknown";
    $("#workspace-quota-note").textContent = "Quota enforcement could not be verified. Do not treat stale storage information as healthy.";
    $("#workspace-budget").textContent = "Unknown";
    $("#workspace-deletion-history").textContent = "Unavailable; refresh before retrying deletion";
    $("#workspace-status").textContent = "Storage measurement unavailable. Refresh to retry; unknown usage does not mean zero.";
  } finally {
    workspaceBusy = false;
    $("#refresh-workspace").disabled = false;
  }
}
$("#refresh-workspace").addEventListener("click", refreshWorkspace);

$("#export-workspace").addEventListener("click", async () => {
  const button = $("#export-workspace"), status = $("#workspace-export-status");
  if (button.disabled) return;
  button.disabled = true; status.textContent = "Preparing a private workspace download…";
  try {
    const response = await fetch("/api/workspace/export", {method:"POST", credentials:"same-origin", cache:"no-store",
      headers:{"Content-Type":"application/json", "X-POC-CSRF":csrf}, body:"{}"});
    if (!response.ok) {
      const error = await response.json();
      if (error.error === "workspace_export_approval_required") {
        const review = await api("/api/workspace/export-request", {});
        status.textContent = review.state === "approved" ? "Your request has been approved. Retry the download." : "Request sent. Follow its status in Export reviews.";
        return;
      }
      throw new Error(error.error || "export_failed");
    }
    const url = URL.createObjectURL(await response.blob()), link = document.createElement("a");
    link.href = url; link.download = "workspace.tar"; document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    status.textContent = "Archive sent to your browser for download. Keep it private.";
  } catch (error) {
    status.textContent = error.message === "workspace_in_use" ? "Stop all your sessions before exporting this workspace." : `Export unavailable (${error.message}). No partial archive was returned.`;
  } finally { button.disabled = false; }
});

const exportReviewDialog = $("#export-review-dialog");
let selectedExportReview = null, exportReviewPending = false, exportReviewLoading = false;
let exportReviewSignature = "", exportReviewRefreshQueued = false;
const reviewLabels = {
  pending: "Awaiting review", approved: "Approved", denied: "Denied",
  used: "Used", expired: "Expired", superseded: "Replaced",
};
function showExportDecision(request, decision) {
  selectedExportReview = {id: request.id, decision};
  const approving = decision === "approve";
  $("#export-review-title").textContent = approving ? "Approve this export?" : "Deny this export?";
  $("#export-review-copy").textContent = approving
    ? `Allow ${request.owner} one download of their workspace archive within five minutes.`
    : `Decline the workspace archive request from ${request.owner}.`;
  $("#confirm-export-review").textContent = approving ? "Approve export" : "Deny export";
  $("#export-review-error").textContent = "";
  exportReviewDialog.showModal();
}

async function refreshExportReviews() {
  if (exportReviewPending) return;
  if (exportReviewLoading) {
    exportReviewRefreshQueued = true;
    return;
  }
  exportReviewLoading = true;
  const status = $("#export-review-status"), list = $("#export-review-list");
  $("#refresh-export-reviews").disabled = true;
  try {
    const data = await api("/api/workspace/export-reviews");
    const member = data.mode === "member";
    const requests = member ? (data.request ? [data.request] : []) : data.requests;
    status.textContent = member
      ? (data.request?.state === "approved" ? "Your export is approved. Download it from Workspace storage."
        : data.request ? "Your latest workspace export request." : "Request an archive from Workspace storage.")
      : requests.length ? `${requests.length}${data.more ? "+" : ""} pending ${requests.length === 1 ? "request" : "requests"}`
        : "No export requests awaiting review.";
    $("#export-review-workspace").hidden = !member;
    const signature = JSON.stringify(data);
    if (signature === exportReviewSignature) return;
    exportReviewSignature = signature;
    list.replaceChildren();
    for (const request of requests) {
      const row = textNode("li", "", "export-review-row");
      const description = textNode("div", "", "export-review-description");
      description.append(textNode("strong", member ? "Workspace archive" : request.owner));
      description.append(textNode("code", request.id));
      if (request.state === "pending" || request.state === "approved") {
        description.append(textNode("small", `Expires ${new Date(request.expires * 1000).toLocaleString()}`));
      }
      row.append(description, pill(reviewLabels[request.state] || request.state,
        request.state === "approved" ? "pass" : request.state === "denied" ? "fail" : "muted-pill"));
      if (!member) {
        const controls = textNode("div", "", "export-review-controls");
        for (const [decision, label, style] of [["deny", "Deny", "secondary-button"], ["approve", "Approve", "primary-button"]]) {
          const control = textNode("button", label, style);
          control.setAttribute("aria-label", `${label} export for ${request.owner}`);
          control.addEventListener("click", () => showExportDecision(request, decision));
          controls.append(control);
        }
        row.append(controls);
      }
      list.append(row);
    }
  } catch {
    exportReviewSignature = "";
    list.replaceChildren();
    $("#export-review-workspace").hidden = true;
    status.textContent = "Export reviews are unavailable. Refresh to try again.";
  } finally {
    exportReviewLoading = false;
    $("#refresh-export-reviews").disabled = false;
    if (exportReviewRefreshQueued) {
      exportReviewRefreshQueued = false;
      refreshExportReviews();
    }
  }
}
$("#refresh-export-reviews").addEventListener("click", refreshExportReviews);
$("#cancel-export-review").addEventListener("click", () => { if (!exportReviewPending) exportReviewDialog.close(); });
exportReviewDialog.addEventListener("cancel", event => { if (exportReviewPending) event.preventDefault(); });
$("#export-review-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (exportReviewPending || !selectedExportReview) return;
  exportReviewPending = true;
  $("#confirm-export-review").disabled = $("#cancel-export-review").disabled = true;
  const {id, decision} = selectedExportReview;
  try {
    await api(`/api/workspace/export-reviews/${id}`, {decision});
    exportReviewDialog.close();
    toast(decision === "approve" ? "Export approved." : "Export denied.");
  } catch (error) {
    $("#export-review-error").textContent = error.message === "workspace_export_review_invalid"
      ? "This request expired or has already been reviewed." : "Unable to record the decision.";
  } finally {
    exportReviewPending = false;
    $("#confirm-export-review").disabled = $("#cancel-export-review").disabled = false;
    await refreshExportReviews();
  }
});
setInterval(() => { if (csrf && location.hash === "#export-reviews" && !exportReviewDialog.open) refreshExportReviews(); }, 15000);

let workspaceDeletion = null, workspaceDeletionBusy = false;
const deletionDialog = $("#workspace-delete-dialog");
$("#prepare-workspace-deletion").addEventListener("click", async () => {
  const button = $("#prepare-workspace-deletion");
  if (button.disabled) return;
  button.disabled = true;
  try {
    workspaceDeletion = await api("/api/workspace/deletion-prepare", {});
    $("#workspace-delete-owner").textContent = `Owner: ${workspaceDeletion.owner}. Only this owner's current managed workspace will be deleted.`;
    $("#workspace-delete-confirmation").value = "";
    $("#confirm-workspace-deletion").disabled = true;
    $("#workspace-delete-error").textContent = "";
    deletionDialog.showModal();
  } catch (error) {
    workspaceDeletion = null;
    $("#workspace-delete-status").textContent = error.message === "migration_rollback_retained" ? "A migration rollback copy is retained. Review or finalize the migration before permanent deletion." : `Deletion unavailable (${error.message}). Stop all workspace consumers and refresh before retrying.`;
  } finally { button.disabled = false; }
});
$("#workspace-delete-confirmation").addEventListener("input", () => {
  $("#confirm-workspace-deletion").disabled = workspaceDeletionBusy || $("#workspace-delete-confirmation").value !== "DELETE WORKSPACE";
});
$("#cancel-workspace-deletion").addEventListener("click", () => { if (!workspaceDeletionBusy) deletionDialog.close(); });
deletionDialog.addEventListener("cancel", event => { if (workspaceDeletionBusy) event.preventDefault(); });
deletionDialog.addEventListener("close", () => { workspaceDeletion = null; $("#workspace-delete-confirmation").value = ""; });
$("#workspace-delete-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (workspaceDeletionBusy || !workspaceDeletion || $("#workspace-delete-confirmation").value !== "DELETE WORKSPACE") return;
  workspaceDeletionBusy = true; $("#confirm-workspace-deletion").disabled = true; $("#cancel-workspace-deletion").disabled = true;
  try {
    await api("/api/workspace/delete", {token: workspaceDeletion.token, confirmation: "DELETE WORKSPACE"});
    deletionDialog.close();
    $("#workspace-delete-status").textContent = "Workspace permanently deleted. A new session will create an empty workspace.";
  } catch (error) {
    deletionDialog.close();
    $("#workspace-delete-status").textContent = `Deletion did not complete or could not be verified (${error.message}). Refresh storage and its audit before preparing a new confirmation.`;
  } finally {
    workspaceDeletionBusy = false; $("#cancel-workspace-deletion").disabled = false;
    await refreshWorkspace();
  }
});
