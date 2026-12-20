/* =========================================================
   LeadQueue — Full Interactive Blue & White Frontend
   ========================================================= */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtTs(ts) {
  if (!ts) return "—";
  try {
    return new Intl.DateTimeFormat("en-PK", { dateStyle: "medium", timeStyle: "short" }).format(new Date(ts));
  } catch {
    return String(ts);
  }
}

function pctScore(s) {
  return Math.round(Number(s || 0) * 100);
}

/* ---- State ---- */
const state = {
  token: localStorage.getItem("lq-token") || null,
  user: null,
  config: null,
  settings: null,
  stats: null,
  lang: localStorage.getItem("lq-lang") || "en",
  theme: localStorage.getItem("lq-theme") || "light",
  matchMode: "existing", // "existing" | "live"
  quickQuery: null,
};

/* ---- API Helper ---- */
async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (!(opts.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const res = await fetch(path, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data.detail || data.message || res.statusText;
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data;
}

/* ---- Toast ---- */
function toast(msg, type = "") {
  $$(".toast").forEach(n => n.remove());
  const el = document.createElement("div");
  el.className = `toast ${type === "ok" ? "toast-ok" : type === "err" ? "toast-err" : ""}`;
  el.setAttribute("role", "alert");
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

/* ---- Modal ---- */
const modalRoot = $("#modal-root");
function openModal(html) {
  modalRoot.innerHTML = `<div class="modal-card">${html}</div>`;
  modalRoot.classList.remove("hidden");
  modalRoot.setAttribute("aria-hidden", "false");
}
function closeModal() {
  modalRoot.classList.add("hidden");
  modalRoot.setAttribute("aria-hidden", "true");
  modalRoot.innerHTML = "";
}
modalRoot.addEventListener("click", e => {
  if (e.target === modalRoot) closeModal();
});

/* ---- Language & Direction ---- */
function applyLanguage(lang) {
  state.lang = lang;
  localStorage.setItem("lq-lang", lang);
  const dict = window.I18N[lang] || window.I18N.en;
  document.documentElement.lang = lang === "ur" ? "ur" : "en";
  document.documentElement.dir = dict.dir || "ltr";

  $$(".lang-btn").forEach(b => b.classList.toggle("active", b.dataset.lang === lang));
  $$("[data-i18n]").forEach(el => {
    const key = el.dataset.i18n;
    if (dict[key]) el.textContent = dict[key];
  });
}

$$(".lang-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    applyLanguage(btn.dataset.lang);
    route();
  });
});

/* ---- Theme (Light / Dark Mode) ---- */
function applyTheme(theme) {
  const mode = theme === "dark" ? "dark" : "light";
  state.theme = mode;
  localStorage.setItem("lq-theme", mode);
  document.documentElement.setAttribute("data-theme", mode);
  const btn = $("#theme-toggle");
  const lbl = $("#theme-label");
  if (btn) btn.setAttribute("aria-checked", String(mode === "dark"));
  if (lbl) lbl.textContent = mode === "dark" ? "Light" : "Dark";
  const settingsToggle = $("#s-dark-mode");
  if (settingsToggle) settingsToggle.checked = mode === "dark";
}

const themeToggleBtn = $("#theme-toggle");
if (themeToggleBtn) {
  themeToggleBtn.addEventListener("click", () => {
    applyTheme(state.theme === "dark" ? "light" : "dark");
  });
}

/* ---- Mobile Nav ---- */
const overlay = document.createElement("div");
overlay.className = "nav-overlay";
document.body.appendChild(overlay);

function closeMobileNav() {
  $(".rail").classList.remove("open");
  overlay.classList.remove("show");
  $("#mobile-menu-btn").setAttribute("aria-expanded", "false");
}
$("#mobile-menu-btn").addEventListener("click", () => {
  const open = $(".rail").classList.toggle("open");
  overlay.classList.toggle("show", open);
  $("#mobile-menu-btn").setAttribute("aria-expanded", String(open));
});
overlay.addEventListener("click", closeMobileNav);

/* ---- Auth & RBAC Helpers ---- */
const ROUTE_ROLES = {
  "/": ["guest", "public", "reviewer", "admin"],
  "/submit": ["public", "reviewer", "admin"],
  "/my-reports": ["public"],
  "/notifications": ["public", "reviewer", "admin"],
  "/matches": ["reviewer", "admin"],
  "/reports": ["reviewer", "admin"],
  "/review": ["reviewer", "admin"],
  "/areas": ["reviewer", "admin"],
  "/model": ["admin"],
  "/performance": ["admin"],
  "/settings": ["admin"],
};

function currentRole() {
  return state.user?.role || "guest";
}
function isReviewer() {
  return state.user && (state.user.role === "reviewer" || state.user.role === "admin");
}
function isAdmin() {
  return state.user && state.user.role === "admin";
}
function canAccessRoute(path) {
  const allowed = ROUTE_ROLES[path] || ["admin"];
  return allowed.includes(currentRole());
}
function applyNavPermissions() {
  const role = currentRole();
  $$(".rail-nav a[data-roles]").forEach(a => {
    const allowed = (a.dataset.roles || "").split(",").map(s => s.trim());
    a.classList.toggle("hidden", !allowed.includes(role));
  });
  const notifBtn = $("#header-notif-btn");
  if (notifBtn) {
    notifBtn.classList.toggle("hidden", role === "guest");
  }
}

function updateAuthUI() {
  const av = $("#user-avatar");
  const nameLbl = $("#user-name-label");
  const roleLbl = $("#user-role-label");
  if (state.user) {
    av.textContent = (state.user.display_name || state.user.username || "U").charAt(0).toUpperCase();
    nameLbl.textContent = state.user.display_name || state.user.username;
    roleLbl.textContent = state.user.role.toUpperCase();
  } else {
    av.textContent = "G";
    nameLbl.textContent = "Guest User";
    roleLbl.textContent = "Sign In";
  }
  applyNavPermissions();
}

async function refreshNotificationsBadge() {
  if (!state.user) {
    ["#nav-notif-badge", "#header-notif-count"].forEach(sel => {
      const el = $(sel);
      if (el) el.classList.add("hidden");
    });
    return;
  }
  try {
    const data = await api("/api/notifications");
    const count = data.unread || 0;
    const navBadge = $("#nav-notif-badge");
    const hdrBadge = $("#header-notif-count");
    [navBadge, hdrBadge].forEach(el => {
      if (!el) return;
      el.textContent = String(count);
      el.classList.toggle("hidden", count === 0);
    });
  } catch { /* ignore */ }
}

function showAuthModal(onSuccess = null) {
  if (state.user) {
    openModal(`
      <div class="modal-header">
        <h2>Account &amp; Role</h2>
        <button class="btn btn-outline btn-sm" id="m-close">Close</button>
      </div>
      <div class="card" style="background:var(--bg-blue-soft);border-color:var(--border-blue);margin-bottom:1rem">
        <div style="font-weight:700;color:var(--navy)">${escapeHtml(state.user.display_name)}</div>
        <div class="muted" style="font-size:.85rem">Username: <code>${escapeHtml(state.user.username)}</code> · Role: <span class="badge badge-blue">${escapeHtml(state.user.role.toUpperCase())}</span></div>
      </div>
      <p class="muted" style="font-size:.85rem;margin-bottom:1rem">
        ${isAdmin()
          ? "Administrator access: you control the entire website — reports, AI matching, review queue, Logistic Regression Model Lab, A*/BFS Area Search, AI Performance, Settings, and User Roles."
          : isReviewer()
            ? "Authorized Reviewer access: you can search matches, review flagged leads, manage report statuses, and use A*/BFS Area Search."
            : "Public Complainant access: you can register new complaints, track your own submitted complaints, and view alerts for your cases. Internal AI & admin pages are restricted."}
      </p>
      <div class="btn-row">
        <button class="btn btn-danger" id="m-logout">Sign Out</button>
        <button class="btn btn-outline" id="m-switch">Switch Account</button>
      </div>
    `);
    $("#m-close").onclick = closeModal;
    $("#m-logout").onclick = async () => {
      await api("/api/auth/logout", { method: "POST" }).catch(() => {});
      state.token = null;
      state.user = null;
      localStorage.removeItem("lq-token");
      updateAuthUI();
      closeModal();
      toast("Signed out.");
      route();
    };
    $("#m-switch").onclick = () => {
      state.token = null;
      state.user = null;
      localStorage.removeItem("lq-token");
      updateAuthUI();
      showAuthModal(onSuccess);
    };
    return;
  }

  openModal(`
    <div class="modal-header">
      <h2>Sign In or Create Account</h2>
      <button class="btn btn-outline btn-sm" id="m-close">Close</button>
    </div>
    <div class="tabs" style="margin-bottom:1rem">
      <button class="tab-btn active" id="auth-tab-login">Sign In</button>
      <button class="tab-btn" id="auth-tab-reg">Register Public Account</button>
    </div>

    <div id="auth-login-pane">
      <div class="card" style="background:var(--bg-blue-soft);border-color:var(--border-blue);margin-bottom:1rem;padding:.85rem">
        <div style="font-size:.78rem;font-weight:700;color:var(--navy);margin-bottom:.45rem">Quick Demo Roles (Click to fill):</div>
        <div class="btn-row">
          <button type="button" class="btn btn-outline btn-sm demo-fill" data-u="reviewer" data-p="review123">Authorized Reviewer</button>
          <button type="button" class="btn btn-outline btn-sm demo-fill" data-u="admin" data-p="admin123">Administrator</button>
          <button type="button" class="btn btn-outline btn-sm demo-fill" data-u="citizen" data-p="public123">Public User</button>
        </div>
      </div>
      <form id="login-form" class="field" style="gap:.8rem">
        <div class="field">
          <label for="l-user">Username</label>
          <input id="l-user" required placeholder="reviewer / admin / citizen" />
        </div>
        <div class="field">
          <label for="l-pass">Password</label>
          <input id="l-pass" type="password" required placeholder="Enter password" />
        </div>
        <button class="btn btn-primary" type="submit">Sign In</button>
      </form>
    </div>

    <form id="reg-form" class="field hidden" style="gap:.8rem">
      <div class="field">
        <label for="r-name">Full Name</label>
        <input id="r-name" required placeholder="e.g. Sara Ahmed" />
      </div>
      <div class="field">
        <label for="r-user">Username</label>
        <input id="r-user" required minlength="3" placeholder="e.g. sara_a" />
      </div>
      <div class="field">
        <label for="r-pass">Password (min 6 chars)</label>
        <input id="r-pass" type="password" required minlength="6" />
      </div>
      <button class="btn btn-primary" type="submit">Create Public Account</button>
    </form>
  `);

  $("#m-close").onclick = closeModal;
  $("#auth-tab-login").onclick = () => {
    $("#auth-tab-login").classList.add("active");
    $("#auth-tab-reg").classList.remove("active");
    $("#auth-login-pane").classList.remove("hidden");
    $("#reg-form").classList.add("hidden");
  };
  $("#auth-tab-reg").onclick = () => {
    $("#auth-tab-reg").classList.add("active");
    $("#auth-tab-login").classList.remove("active");
    $("#reg-form").classList.remove("hidden");
    $("#auth-login-pane").classList.add("hidden");
  };

  $$(".demo-fill").forEach(b => {
    b.onclick = () => {
      $("#l-user").value = b.dataset.u;
      $("#l-pass").value = b.dataset.p;
    };
  });

  $("#login-form").onsubmit = async e => {
    e.preventDefault();
    try {
      const out = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: $("#l-user").value, password: $("#l-pass").value }),
      });
      state.token = out.token;
      state.user = out.user;
      localStorage.setItem("lq-token", out.token);
      updateAuthUI();
      closeModal();
      toast(`Signed in as ${out.user.display_name} (${out.user.role})`, "ok");
      if (onSuccess) onSuccess();
      else route();
    } catch (err) {
      toast(err.message, "err");
    }
  };

  $("#reg-form").onsubmit = async e => {
    e.preventDefault();
    try {
      const out = await api("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          display_name: $("#r-name").value,
          username: $("#r-user").value,
          password: $("#r-pass").value,
        }),
      });
      state.token = out.token;
      state.user = out.user;
      localStorage.setItem("lq-token", out.token);
      updateAuthUI();
      closeModal();
      toast(`Account created! Signed in as ${out.user.display_name}`, "ok");
      if (onSuccess) onSuccess();
      else route();
    } catch (err) {
      toast(err.message, "err");
    }
  };
}

$("#auth-pill").addEventListener("click", () => showAuthModal());

/* ---- Shared Data Loaders ---- */
async function ensureReady() {
  if (!state.config) state.config = await api("/api/config");
  if (!state.settings) state.settings = await api("/api/settings");
  if (state.token && !state.user) {
    try {
      const me = await api("/api/auth/me");
      state.user = me.user;
    } catch {
      state.token = null;
      localStorage.removeItem("lq-token");
    }
    updateAuthUI();
  } else {
    updateAuthUI();
  }
}

function areaOptions(selected = "F-7", includeAll = false) {
  const opts = (state.config?.areas || []).map(
    a => `<option value="${escapeHtml(a)}" ${a === selected ? "selected" : ""}>${escapeHtml(a)}</option>`
  );
  if (includeAll) opts.unshift(`<option value="">All locations</option>`);
  return opts.join("");
}

function statusBadgeHtml(lifecycle) {
  const map = {
    open: ["badge-blue", "Open"],
    under_review: ["badge-warn", "Under Review"],
    lead_approved: ["badge-ok", "Lead Approved"],
    resolved: ["badge-ok", "Resolved"],
    closed: ["badge-neutral", "Closed"],
  };
  const [cls, label] = map[lifecycle] || ["badge-neutral", lifecycle || "Open"];
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

function leadBandBadge(band) {
  if (band === "strong_lead") return `<span class="badge badge-ok">Strong Lead · Human Verify</span>`;
  if (band === "possible_lead") return `<span class="badge badge-blue">Possible Lead · Human Verify</span>`;
  return `<span class="badge badge-neutral">Weak Lead · Human Verify</span>`;
}

function shouldBlurPhoto() {
  return Boolean(state.settings?.blur_photos_for_public) && !isReviewer();
}

function nlpBlock(nlp) {
  if (!nlp) return "";
  const chips = arr => (arr && arr.length)
    ? arr.map(x => `<span class="chip">${escapeHtml(x)}</span>`).join("")
    : `<span class="muted" style="font-size:.8rem">none</span>`;
  return `
    <div class="card" style="background:var(--bg-subtle);margin-bottom:1rem">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.6rem;flex-wrap:wrap;gap:.5rem">
        <h3>NLP Concept Normalization</h3>
        <span class="badge badge-blue">English · Urdu · Roman Urdu</span>
      </div>
      <div style="font-size:.84rem;margin-bottom:.5rem">
        <strong>Canonical concepts:</strong> <code style="color:var(--blue)">${escapeHtml(nlp.canonical_text || "—")}</code>
      </div>
      <div class="grid-3">
        <div><div class="muted" style="font-size:.76rem;margin-bottom:.25rem">Colours</div><div class="chips">${chips(nlp.colors)}</div></div>
        <div><div class="muted" style="font-size:.76rem;margin-bottom:.25rem">Items / Garments</div><div class="chips">${chips(nlp.items)}</div></div>
        <div><div class="muted" style="font-size:.76rem;margin-bottom:.25rem">Colour + Item Pairs</div><div class="chips">${chips(nlp.pairs)}</div></div>
      </div>
    </div>`;
}

/* =========================================================
   SHARED MATCH CARDS RENDERER
   ========================================================= */
function renderMatchCards(ranking, { allowReview = true, allowFlag = true } = {}) {
  if (!ranking) return "";
  const q = ranking.query;
  const matches = ranking.matches || [];

  const qPhoto = q.photo_url
    ? `<img src="${escapeHtml(q.photo_url)}" alt="Query photo" class="photo-thumb ${shouldBlurPhoto() ? "blurred" : ""}" />`
    : "";

  const queryHeader = `
    <div class="query-summary-card">
      <div style="display:flex;gap:1rem;align-items:flex-start">
        ${qPhoto}
        <div style="flex:1">
          <div style="display:flex;align-items:center;gap:.5rem;flex-wrap:wrap;margin-bottom:.35rem">
            <span class="badge badge-blue">QUERY · ${escapeHtml(q.report_id)}</span>
            <span class="badge ${q.status === "lost" ? "badge-danger" : "badge-ok"}">${escapeHtml(q.status.toUpperCase())} ${escapeHtml(q.kind.toUpperCase())}</span>
            ${statusBadgeHtml(q.lifecycle_status)}
            <span class="muted" style="font-size:.8rem">${escapeHtml(q.area || "Unknown area")} · ${fmtTs(q.timestamp)}</span>
          </div>
          <p style="font-weight:500;color:var(--navy)">${escapeHtml(q.description)}</p>
          <p style="font-size:.78rem;color:var(--warn);font-weight:600;margin-top:.4rem">${escapeHtml(ranking.disclaimer)}</p>
        </div>
      </div>
    </div>`;

  if (!matches.length) {
    return queryHeader + `
      <div class="card empty-state">
        <h3>No matching leads found for these filters</h3>
        <p class="muted">Try widening your location radius or switching matching method.</p>
      </div>`;
  }

  const cards = matches.map(m => {
    const comps = m.components || {};
    const barDefs = [
      ["text", "Text"],
      ["entity", "Visual/Clothing"],
      ["attr", "Attributes"],
      ["spatiotemporal", "Location & Time"],
    ];
    const barsHtml = barDefs.filter(([k]) => comps[k] != null).map(([k, lbl]) => {
      const val = Math.round(comps[k] * 100);
      return `
        <div>
          <div class="score-bar-label"><span>${lbl}</span><span>${val}%</span></div>
          <div class="bar-track"><div class="bar-fill" style="width:${val}%"></div></div>
        </div>`;
    }).join("");

    const matchItems = (m.matching_details && m.matching_details.length ? m.matching_details : m.reasons || [])
      .map(r => `<li>${escapeHtml(r)}</li>`).join("");
    const conflictItems = (m.conflicts || []).map(c => `<li>${escapeHtml(c)}</li>`).join("");

    const photoHtml = m.photo_url
      ? `<img src="${escapeHtml(m.photo_url)}" alt="Candidate photo" class="photo-thumb ${shouldBlurPhoto() ? "blurred" : ""}" />`
      : "";

    const isLr = ranking.method === "logreg" && m.lr_probability != null;
    const scoreSubtitle = isLr ? "P(match)" : "Similarity";
    const predBadge = isLr && m.prediction_label
      ? `<span class="badge ${m.prediction_label === "likely_match" ? "badge-ok" : m.prediction_label === "possible_lead" ? "badge-warn" : "badge-gray"}">${escapeHtml(m.prediction_label.replace(/_/g, " "))}</span>`
      : "";

    const lrContribHtml = isLr && Array.isArray(m.lr_contributions) && m.lr_contributions.length
      ? (() => {
          const maxAbs = Math.max(...m.lr_contributions.map(c => Math.abs(c.contribution)), 0.5);
          const rows = m.lr_contributions.slice(0, 6).map(c => {
            const pct = Math.min(50, Math.round((Math.abs(c.contribution) / maxAbs) * 50));
            const isPos = c.contribution >= 0;
            const style = isPos ? `left:50%;width:${pct}%` : `right:50%;width:${pct}%`;
            return `<div class="lr-contrib-row">
              <span>${escapeHtml(c.label)}</span>
              <div class="lr-contrib-track"><div class="lr-contrib-zero"></div><div class="lr-contrib-bar ${isPos ? "pos" : "neg"}" style="${style}"></div></div>
              <span class="mono" style="text-align:end;color:${isPos ? "var(--ok)" : "var(--danger)"};font-weight:700">${isPos ? "+" : ""}${c.contribution.toFixed(2)}</span>
            </div>`;
          }).join("");
          return `<details class="lr-contrib-box">
            <summary style="cursor:pointer;font-weight:700;font-size:.82rem;color:var(--navy)">
              Logistic Regression Breakdown · logit z = ${Number(m.lr_logit).toFixed(2)} (intercept ${Number(m.lr_intercept).toFixed(2)}) → P = ${(m.lr_probability * 100).toFixed(1)}%
            </summary>
            <div style="margin-top:.65rem">${rows}</div>
          </details>`;
        })()
      : "";

    const extraTools = q.report_id !== "PREVIEW-0001"
      ? `<button class="btn btn-outline btn-sm" data-compare="${escapeHtml(m.report_id)}">Compare Side-by-Side</button>
         ${q.area && m.area ? `<button class="btn btn-outline btn-sm" data-route-from="${escapeHtml(q.area)}" data-route-to="${escapeHtml(m.area)}" data-route-slot="${escapeHtml(m.report_id)}">Route (A* / BFS)</button>` : ""}`
      : "";

    const actionHtml = allowReview && isReviewer()
      ? `<div class="btn-row">
           ${extraTools}
           <input class="review-note-in" data-note="${escapeHtml(m.report_id)}" placeholder="Reviewer note (optional)" style="width:200px" />
           <button class="btn btn-ok btn-sm" data-dec="approved_as_lead" data-cid="${escapeHtml(m.report_id)}" data-score="${m.score}">Approve Lead</button>
           <button class="btn btn-danger btn-sm" data-dec="rejected" data-cid="${escapeHtml(m.report_id)}" data-score="${m.score}">Reject</button>
           <button class="btn btn-warn btn-sm" data-dec="needs_more_info" data-cid="${escapeHtml(m.report_id)}" data-score="${m.score}">Request Info</button>
         </div>`
      : `<div class="btn-row">
           ${extraTools}
           ${allowFlag && q.report_id !== "PREVIEW-0001" ? `<button class="btn btn-outline btn-sm" data-flag="${escapeHtml(m.report_id)}" data-score="${m.score}">Flag for Reviewer Verification</button>` : ""}
           <span class="muted" style="font-size:.78rem">${allowReview ? "Sign in as Authorized Reviewer to approve/reject" : "Save report to enable formal review"}</span>
         </div>`;

    return `
      <article class="lead-card" data-lead="${escapeHtml(m.report_id)}">
        <div class="lead-header">
          <div style="display:flex;gap:.9rem;align-items:flex-start">
            ${photoHtml}
            <div>
              <div class="lead-meta" style="margin-bottom:.35rem">
                <span class="lead-rank">#${m.rank}</span>
                <span class="lead-id">${escapeHtml(m.report_id)}</span>
                ${leadBandBadge(m.lead_band)}
                ${predBadge}
                ${statusBadgeHtml(m.lifecycle_status)}
              </div>
              <p style="color:var(--text-primary);font-size:.95rem">${escapeHtml(m.description)}</p>
              <div class="muted" style="font-size:.8rem;margin-top:.3rem">
                <strong>Location:</strong> ${escapeHtml(m.area || "—")}
                ${m.distance_km != null ? `(${m.distance_km} km away)` : ""}
                · <strong>Date:</strong> ${fmtTs(m.timestamp)}
                ${m.age != null ? `· <strong>Age:</strong> ${m.age}` : ""}
                ${m.gender ? `· <strong>Gender:</strong> ${escapeHtml(m.gender)}` : ""}
                ${m.category ? `· <strong>Category:</strong> ${escapeHtml(m.category)}` : ""}
                ${m.brand ? `· <strong>Brand:</strong> ${escapeHtml(m.brand)}` : ""}
              </div>
            </div>
          </div>
          <div class="score-pill">
            <strong>${pctScore(m.score)}%</strong>
            <span>${scoreSubtitle}</span>
          </div>
        </div>

        ${barsHtml ? `<div class="score-bars">${barsHtml}</div>` : ""}
        ${lrContribHtml}

        <div class="details-conflict-grid">
          <div class="match-box">
            <h4>Why Connected (Matching Details)</h4>
            ${matchItems ? `<ul class="bullet-list">${matchItems}</ul>` : `<p class="muted" style="font-size:.82rem">Overall text &amp; context similarity.</p>`}
          </div>
          <div class="conflict-box">
            <h4>Conflicting Information to Check</h4>
            ${conflictItems ? `<ul class="bullet-list">${conflictItems}</ul>` : `<p style="font-size:.82rem;color:#065f46">No direct attribute conflicts detected. Human verification still required.</p>`}
          </div>
        </div>

        <div class="lead-footer">
          <span class="muted" style="font-size:.76rem">Contact: <code>${escapeHtml(m.contact_masked || "Hidden until approved")}</code></span>
          ${actionHtml}
        </div>
        <div class="route-slot" data-route-container="${escapeHtml(m.report_id)}"></div>
        <div class="contact-slot" data-slot="${escapeHtml(m.report_id)}"></div>
      </article>`;
  }).join("");

  return queryHeader + `<div class="lead-list">${cards}</div>`;
}

function bindMatchActions(container, queryId) {
  container.querySelectorAll("button[data-dec]").forEach(btn => {
    btn.onclick = async () => {
      const cid = btn.dataset.cid;
      const note = container.querySelector(`[data-note="${cid}"]`)?.value || "";
      btn.disabled = true;
      try {
        const out = await api("/api/review", {
          method: "POST",
          body: JSON.stringify({
            query_id: queryId,
            candidate_id: cid,
            score: Number(btn.dataset.score),
            decision: btn.dataset.dec,
            reviewer: state.user?.display_name || "",
            note,
          }),
        });
        toast(`Decision saved: ${out.entry.decision.replace(/_/g, " ")}`, "ok");
        refreshNotificationsBadge();
        if (out.contact) {
          const slot = container.querySelector(`[data-slot="${cid}"]`);
          if (slot) {
            slot.innerHTML = `
              <div class="match-box" style="margin-top:.75rem">
                <h4>Authorized Reviewer Contact Access</h4>
                <div style="font-size:.88rem"><strong>Candidate Contact:</strong> ${escapeHtml(out.contact.value || "Not provided")}</div>
                <div style="font-size:.88rem"><strong>Query Contact:</strong> ${escapeHtml(out.contact.query_contact || "Not provided")}</div>
                <div class="muted" style="font-size:.75rem;margin-top:.2rem">${escapeHtml(out.reminder)}</div>
              </div>`;
          }
        }
      } catch (err) {
        toast(err.message, "err");
        btn.disabled = false;
      }
    };
  });

  container.querySelectorAll("button[data-flag]").forEach(btn => {
    btn.onclick = async () => {
      const cid = btn.dataset.flag;
      btn.disabled = true;
      try {
        await api("/api/leads/flag", {
          method: "POST",
          body: JSON.stringify({
            query_id: queryId,
            candidate_id: cid,
            score: Number(btn.dataset.score),
            reason: "Flagged from AI match results for human verification",
          }),
        });
        btn.textContent = "Flagged for Review";
        toast("Lead flagged for authorized reviewer verification.", "ok");
        refreshNotificationsBadge();
      } catch (err) {
        toast(err.message, "err");
        btn.disabled = false;
      }
    };
  });

  container.querySelectorAll("button[data-compare]").forEach(btn => {
    btn.onclick = () => openCompareModal(queryId, btn.dataset.compare);
  });

  container.querySelectorAll("button[data-route-slot]").forEach(btn => {
    btn.onclick = async () => {
      const slot = container.querySelector(`[data-route-container="${btn.dataset.routeSlot}"]`);
      if (!slot) return;
      slot.innerHTML = `<div class="lr-contrib-box muted">Computing A* and BFS routes…</div>`;
      try {
        const res = await api(`/api/search/path?start=${encodeURIComponent(btn.dataset.routeFrom)}&goal=${encodeURIComponent(btn.dataset.routeTo)}&algo=both`);
        const a = res.astar;
        const b = res.bfs;
        slot.innerHTML = `
          <div class="lr-contrib-box">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.35rem;flex-wrap:wrap;gap:.5rem">
              <strong style="font-size:.82rem;color:var(--navy)">Area Graph Search: ${escapeHtml(res.start)} → ${escapeHtml(res.goal)}</strong>
              <a href="#/areas" class="btn btn-outline btn-sm">Open Interactive Map</a>
            </div>
            <div style="font-size:.82rem;margin-bottom:.25rem">
              <span class="badge badge-ok">A* Search</span>
              <strong>${a.total_km} km</strong> (${a.hops} hops, ${a.nodes_explored} nodes explored):
              <span class="mono">${escapeHtml(a.path.join(" → "))}</span>
            </div>
            <div style="font-size:.82rem">
              <span class="badge badge-blue">BFS</span>
              <strong>${b.total_km} km</strong> (${b.hops} hops, ${b.nodes_explored} nodes explored):
              <span class="mono">${escapeHtml(b.path.join(" → "))}</span>
            </div>
          </div>`;
      } catch (err) {
        slot.innerHTML = `<div class="conflict-box" style="margin-top:.6rem">${escapeHtml(err.message)}</div>`;
      }
    };
  });
}

async function openCompareModal(queryId, candidateId) {
  const root = $("#modal-root");
  root.classList.remove("hidden");
  root.setAttribute("aria-hidden", "false");
  root.innerHTML = `<div class="modal-card modal-wide"><div class="empty-state">Loading side-by-side comparison…</div></div>`;
  try {
    const d = await api(`/api/compare?query_id=${encodeURIComponent(queryId)}&candidate_id=${encodeURIComponent(candidateId)}`);
    const q = d.query;
    const c = d.candidate;
    const probPct = d.lr ? (d.lr.probability * 100).toFixed(1) : "—";
    const contribRows = d.lr
      ? d.lr.contributions.map(it => {
          const pos = it.contribution >= 0;
          return `<tr>
            <td>${escapeHtml(it.label)}</td>
            <td class="mono">${Number(it.value).toFixed(3)}</td>
            <td class="mono">${Number(it.coef).toFixed(3)}</td>
            <td class="mono" style="color:${pos ? "var(--ok)" : "var(--danger)"};font-weight:700">${pos ? "+" : ""}${Number(it.contribution).toFixed(3)}</td>
          </tr>`;
        }).join("")
      : "";
    const routeHtml = d.route
      ? `<div class="lr-contrib-box" style="margin-top:.9rem">
          <strong style="font-size:.82rem;color:var(--navy)">Area Search Routes (${escapeHtml(q.area)} → ${escapeHtml(c.area)})</strong>
          <div style="font-size:.82rem;margin-top:.35rem"><span class="badge badge-ok">A*</span> ${d.route.astar.total_km} km · ${d.route.astar.hops} hops · ${escapeHtml(d.route.astar.path.join(" → "))}</div>
          <div style="font-size:.82rem;margin-top:.2rem"><span class="badge badge-blue">BFS</span> ${d.route.bfs.total_km} km · ${d.route.bfs.hops} hops · ${escapeHtml(d.route.bfs.path.join(" → "))}</div>
        </div>`
      : "";

    root.innerHTML = `
      <div class="modal-card modal-wide">
        <div class="modal-header">
          <div>
            <h2>Side-by-Side Lead Comparison</h2>
            <p class="muted" style="font-size:.82rem">${escapeHtml(d.disclaimer)}</p>
          </div>
          <div class="btn-row">
            <button class="btn btn-outline btn-sm" id="cmp-print">Print Case Sheet</button>
            <button class="btn btn-outline btn-sm" id="cmp-close">Close</button>
          </div>
        </div>

        <div class="print-only-header">
          <h1>LeadQueue — Potential Lead Case Sheet</h1>
          <p><strong>Leads Only:</strong> Not identity confirmation. Contact details masked.</p>
        </div>

        ${d.lr ? `<div class="sim-prob-display" style="padding:.85rem 1rem">
          <div style="font-size:.78rem;font-weight:700;color:var(--blue);text-transform:uppercase">Logistic Regression Predicted Probability</div>
          <div class="sim-prob-value" style="font-size:2rem">${probPct}%</div>
          <div class="formula-pill">z = ${Number(d.lr.logit).toFixed(3)} · intercept = ${Number(d.lr.intercept).toFixed(3)} · label = ${escapeHtml(d.lr.prediction_label)}</div>
        </div>` : ""}

        <div class="grid-2" style="margin-bottom:.9rem">
          <div class="card" style="padding:.9rem">
            <span class="badge badge-danger" style="margin-bottom:.35rem">QUERY · ${escapeHtml(q.report_id)}</span>
            <p style="font-size:.88rem;margin:.35rem 0">${escapeHtml(q.description)}</p>
            <div class="muted" style="font-size:.78rem">Area: <strong>${escapeHtml(q.area || "—")}</strong> · Date: ${fmtTs(q.timestamp)}</div>
            <div class="chips" style="margin-top:.5rem">${(d.query_nlp.pairs || []).map(p => `<span class="chip">${escapeHtml(p)}</span>`).join("")}</div>
          </div>
          <div class="card" style="padding:.9rem">
            <span class="badge badge-ok" style="margin-bottom:.35rem">CANDIDATE · ${escapeHtml(c.report_id)}</span>
            <p style="font-size:.88rem;margin:.35rem 0">${escapeHtml(c.description)}</p>
            <div class="muted" style="font-size:.78rem">Area: <strong>${escapeHtml(c.area || "—")}</strong> · Date: ${fmtTs(c.timestamp)}</div>
            <div class="chips" style="margin-top:.5rem">${(d.candidate_nlp.pairs || []).map(p => `<span class="chip">${escapeHtml(p)}</span>`).join("")}</div>
          </div>
        </div>

        <div class="details-conflict-grid" style="margin-bottom:.9rem">
          <div class="match-box">
            <h4>Matching Evidence</h4>
            <ul class="bullet-list">${(d.matching_details || []).map(x => `<li>${escapeHtml(x)}</li>`).join("") || "<li>See feature weights below.</li>"}</ul>
          </div>
          <div class="conflict-box">
            <h4>Conflicts to Verify</h4>
            <ul class="bullet-list">${(d.conflicts || []).map(x => `<li>${escapeHtml(x)}</li>`).join("") || "<li>No direct attribute conflicts detected.</li>"}</ul>
          </div>
        </div>

        ${contribRows ? `<div class="table-wrapper"><table><thead><tr><th>Feature</th><th>Value</th><th>LR Coef (w)</th><th>Contribution</th></tr></thead><tbody>${contribRows}</tbody></table></div>` : ""}
        ${routeHtml}
      </div>`;

    $("#cmp-close").onclick = () => {
      root.classList.add("hidden");
      root.setAttribute("aria-hidden", "true");
    };
    $("#cmp-print").onclick = () => window.print();
    root.onclick = (e) => {
      if (e.target === root) {
        root.classList.add("hidden");
        root.setAttribute("aria-hidden", "true");
      }
    };
  } catch (err) {
    root.innerHTML = `<div class="modal-card"><div class="conflict-box">${escapeHtml(err.message)}</div><button class="btn btn-outline" style="margin-top:1rem" onclick="document.getElementById('modal-root').classList.add('hidden')">Close</button></div>`;
  }
}

/* =========================================================
   1. DASHBOARD (TAILORED BY ROLE: GUEST / PUBLIC / REVIEWER / ADMIN)
   ========================================================= */
async function renderDashboard() {
  const view = $("#view");
  const role = currentRole();
  refreshNotificationsBadge();

  // ---- Public User Portal (Only their own complaints!) ----
  if (role === "public") {
    view.innerHTML = `<div class="card empty-state">Loading your complaints…</div>`;
    const data = await api("/api/my-reports");
    const rows = data.reports || [];
    const openCount = rows.filter(r => (r.lifecycle_status || "open") === "open").length;
    const reviewCount = rows.filter(r => ["under_review", "lead_approved"].includes(r.lifecycle_status)).length;
    const resolvedCount = rows.filter(r => ["resolved", "closed"].includes(r.lifecycle_status)).length;

    const recent = rows.slice(0, 5).map(r => `
      <tr class="clickable" onclick="location.hash='#/my-reports'">
        <td class="mono"><strong>${escapeHtml(r.report_id)}</strong></td>
        <td><span class="badge ${r.status === "lost" ? "badge-danger" : "badge-ok"}">${escapeHtml(r.status.toUpperCase())} ${escapeHtml(r.kind.toUpperCase())}</span></td>
        <td>${escapeHtml((r.description || "").slice(0, 75))}${(r.description || "").length > 75 ? "…" : ""}</td>
        <td>${escapeHtml(r.area || "—")}</td>
        <td>${statusBadgeHtml(r.lifecycle_status)}</td>
      </tr>`).join("");

    view.innerHTML = `
      <section class="hero-banner" style="grid-template-columns:1fr">
        <div>
          <span class="badge badge-blue" style="margin-bottom:.6rem;background:rgba(255,255,255,.18);color:#fff;border-color:rgba(255,255,255,.3)">Public Complaint Portal</span>
          <h1>Welcome, ${escapeHtml(state.user.display_name || state.user.username)}</h1>
          <p>Register a missing person or lost item complaint and track the verification status of your own submitted reports. Internal review, AI model controls, and other users' records are restricted to authorized staff.</p>
          <div class="btn-row" style="margin-top:1rem">
            <a href="#/submit" class="btn btn-white">Register New Complaint</a>
            <a href="#/my-reports" class="btn btn-primary" style="border:1px solid rgba(255,255,255,.35)">View My Complaints (${rows.length})</a>
            <a href="#/notifications" class="btn btn-primary" style="border:1px solid rgba(255,255,255,.35)">My Alerts</a>
          </div>
        </div>
      </section>

      <section class="stat-grid-6" style="grid-template-columns:repeat(4,minmax(0,1fr));margin-bottom:1.25rem">
        <div class="stat-card"><div class="stat-label">My Complaints</div><div class="stat-value">${rows.length}</div></div>
        <div class="stat-card"><div class="stat-label">Open</div><div class="stat-value">${openCount}</div></div>
        <div class="stat-card"><div class="stat-label">Under Review / Lead Found</div><div class="stat-value">${reviewCount}</div></div>
        <div class="stat-card"><div class="stat-label">Resolved</div><div class="stat-value">${resolvedCount}</div></div>
      </section>

      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.8rem;flex-wrap:wrap;gap:.5rem">
          <h2>My Recent Complaints</h2>
          <a href="#/my-reports" class="btn btn-outline btn-sm">See All</a>
        </div>
        ${rows.length ? `
          <div class="table-wrapper">
            <table>
              <thead><tr><th>Report ID</th><th>Type</th><th>Description</th><th>Area</th><th>Status</th></tr></thead>
              <tbody>${recent}</tbody>
            </table>
          </div>` : `
          <div class="empty-state" style="padding:1.8rem">
            <p>You have not registered any complaints yet.</p>
            <a href="#/submit" class="btn btn-primary" style="margin-top:.75rem">Submit Your First Complaint</a>
          </div>`}
      </div>`;
    return;
  }

  // ---- Guest Public Landing ----
  if (role === "guest") {
    view.innerHTML = `
      <section class="hero-banner" style="grid-template-columns:1fr">
        <div>
          <span class="badge" style="margin-bottom:.65rem;background:rgba(255,255,255,.16);color:#fff;border-color:rgba(255,255,255,.32)">24/7 Online Portal · English · اردو · Roman Urdu</span>
          <h1>${escapeHtml(t("hero_title"))}</h1>
          <p>An online platform dedicated to helping reconnect missing persons and lost or found items across Islamabad &amp; Rawalpindi. Complaints are registered 24/7, matched using AI-assisted analysis, and handled with strict privacy protection and human verification.</p>
          <div class="btn-row" style="margin-top:1.1rem">
            <button type="button" class="btn btn-white" id="guest-signin-btn">Sign In / Register Account</button>
          </div>
        </div>
      </section>

      <div class="grid-3" style="margin-bottom:1.25rem">
        <div class="card">
          <span class="badge badge-blue" style="margin-bottom:.55rem">24/7 Service</span>
          <h3 style="margin-bottom:.35rem">Complaints Registered Anytime</h3>
          <p class="muted" style="font-size:.86rem">Supports missing person, found person, lost item, and found item reports around the clock with descriptions, locations, and optional photos.</p>
        </div>
        <div class="card">
          <span class="badge badge-ok" style="margin-bottom:.55rem">Smart Matching</span>
          <h3 style="margin-bottom:.35rem">Multilingual AI Lead Search</h3>
          <p class="muted" style="font-size:.86rem">Understands English, Urdu, and Roman Urdu descriptions — comparing clothing, colors, attributes, nearby areas, and time to surface potential leads.</p>
        </div>
        <div class="card">
          <span class="badge badge-warn" style="margin-bottom:.55rem">Safety First</span>
          <h3 style="margin-bottom:.35rem">Privacy &amp; Human Verification</h3>
          <p class="muted" style="font-size:.86rem">No facial recognition or biometrics. Phone numbers and personal details stay masked, and every suggested match is strictly a lead requiring human verification.</p>
        </div>
      </div>

      <div class="card" style="background:var(--bg-blue-soft);border-color:var(--border-blue)">
        <h2 style="margin-bottom:.65rem">What This Website Does</h2>
        <div class="grid-3">
          <div>
            <strong style="color:var(--navy);font-size:.9rem">1. Report Logging</strong>
            <p class="muted" style="font-size:.84rem;margin-top:.2rem">Collects clear, structured details for missing persons and misplaced belongings with area and timestamp records.</p>
          </div>
          <div>
            <strong style="color:var(--navy);font-size:.9rem">2. Potential Lead Ranking</strong>
            <p class="muted" style="font-size:.84rem;margin-top:.2rem">Highlights matching clues and possible conflicts side by side to assist faster, more careful case checks.</p>
          </div>
          <div>
            <strong style="color:var(--navy);font-size:.9rem">3. Status &amp; Alerts</strong>
            <p class="muted" style="font-size:.84rem;margin-top:.2rem">Tracks case progress from open to resolved and keeps updates organized in one secure place.</p>
          </div>
        </div>
      </div>`;
    $("#guest-signin-btn").onclick = () => showAuthModal();
    return;
  }

  // ---- Reviewer / Administrator Operational Dashboard ----
  view.innerHTML = `<div class="card empty-state">Loading dashboard…</div>`;
  const [stats, leadsData, metrics] = await Promise.all([
    api("/api/stats"),
    api("/api/potential-leads?limit=4"),
    api("/api/metrics"),
  ]);
  state.stats = stats;

  const areas = Object.entries(stats.by_area || {});
  const maxA = Math.max(...areas.map(([, v]) => v), 1);
  const areaBars = areas.map(([name, val]) => `
    <div class="area-bar">
      <div style="font-weight:600;color:var(--navy)">${escapeHtml(name)}</div>
      <div class="area-track"><div class="area-fill" style="width:${Math.round((val / maxA) * 100)}%"></div></div>
      <div class="mono" style="text-align:end;color:var(--text-secondary)">${val}</div>
    </div>`).join("");

  const proposed = (metrics.rows || []).find(r => r.subset === "all" && String(r.method).includes("Logistic Regression"))
    || (metrics.rows || []).find(r => r.subset === "all" && String(r.method).includes("Hybrid") && !String(r.method).includes("without"));
  const lrAuc = metrics.logreg?.test_metrics?.roc_auc;

  const spotlight = (leadsData.leads || []).map(l => `
    <div class="card card-hover" style="padding:1rem">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.4rem">
        <span class="mono" style="font-weight:700;color:var(--blue)">${escapeHtml(l.query_id)} ↔ ${escapeHtml(l.candidate_id)}</span>
        <span class="badge badge-blue">${pctScore(l.score)}% Lead</span>
      </div>
      <p style="font-size:.84rem;color:var(--text-secondary);margin-bottom:.5rem">${escapeHtml(l.query_desc.slice(0, 95))}…</p>
      <div style="display:flex;justify-content:space-between;align-items:center">
        <span class="muted" style="font-size:.76rem">${escapeHtml(l.query_area || "—")} ↔ ${escapeHtml(l.candidate_area || "—")}</span>
        <button class="btn btn-outline btn-sm dash-inspect" data-qid="${escapeHtml(l.query_id)}">Inspect Lead</button>
      </div>
    </div>`).join("");

  view.innerHTML = `
    <section class="hero-banner">
      <div>
        <h1>${isAdmin() ? "Administrator Control Center" : "Authorized Reviewer Workspace"}</h1>
        <p>${escapeHtml(t("hero_desc"))}</p>
        <div class="btn-row">
          <a href="#/matches" class="btn btn-white">${escapeHtml(t("hero_match_btn"))}</a>
          <a href="#/submit" class="btn btn-primary" style="border:1px solid rgba(255,255,255,.35)">${escapeHtml(t("hero_submit_btn"))}</a>
        </div>
      </div>
      <div class="hero-quick-box">
        <label for="dash-quick-q">${escapeHtml(t("hero_quick_label"))}</label>
        <div class="hero-search-row">
          <input id="dash-quick-q" placeholder="${escapeHtml(t("hero_quick_placeholder"))}" />
          <button class="btn btn-primary" id="dash-quick-go">${escapeHtml(t("hero_quick_btn"))}</button>
        </div>
        <div class="btn-row" style="margin-top:.65rem">
          <select id="dash-quick-kind" style="width:auto;padding:.35rem .6rem;font-size:.8rem">
            <option value="item">Item</option>
            <option value="person">Person</option>
          </select>
          <select id="dash-quick-area" style="width:auto;padding:.35rem .6rem;font-size:.8rem">
            ${areaOptions("F-7", true)}
          </select>
        </div>
      </div>
    </section>

    <section class="stat-grid-6" aria-label="Dashboard statistics">
      <div class="stat-card">
        <div class="stat-top"><span class="stat-label">${escapeHtml(t("stat_missing_persons"))}</span><span class="stat-icon red">👤</span></div>
        <div class="stat-value">${stats.missing_persons}</div>
      </div>
      <div class="stat-card">
        <div class="stat-top"><span class="stat-label">${escapeHtml(t("stat_found_persons"))}</span><span class="stat-icon green">🤝</span></div>
        <div class="stat-value">${stats.found_persons}</div>
      </div>
      <div class="stat-card">
        <div class="stat-top"><span class="stat-label">${escapeHtml(t("stat_lost_items"))}</span><span class="stat-icon amber">🎒</span></div>
        <div class="stat-value">${stats.lost_items}</div>
      </div>
      <div class="stat-card">
        <div class="stat-top"><span class="stat-label">${escapeHtml(t("stat_found_items"))}</span><span class="stat-icon sky">📦</span></div>
        <div class="stat-value">${stats.found_items}</div>
      </div>
      <div class="stat-card">
        <div class="stat-top"><span class="stat-label">${escapeHtml(t("stat_potential_matches"))}</span><span class="stat-icon blue">🔎</span></div>
        <div class="stat-value">${stats.potential_matches}</div>
      </div>
      <div class="stat-card">
        <div class="stat-top"><span class="stat-label">${escapeHtml(t("stat_resolved_cases"))}</span><span class="stat-icon navy">✅</span></div>
        <div class="stat-value">${stats.resolved_cases}</div>
      </div>
    </section>

    <div class="grid-2" style="margin-bottom:1.3rem">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.85rem">
          <h2>High-Priority Potential Leads</h2>
          <a href="#/matches" class="btn btn-outline btn-sm">View AI Matcher</a>
        </div>
        <div class="grid-2">${spotlight || `<p class="muted">No leads detected yet.</p>`}</div>
      </div>

      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.85rem;flex-wrap:wrap;gap:.4rem">
          <h2>Active Areas &amp; AI Accuracy</h2>
          ${proposed ? `<span class="badge badge-ok">LR F1: ${(Number(proposed.F1 || 0) * 100).toFixed(1)}%${lrAuc != null ? ` · AUC: ${Number(lrAuc).toFixed(3)}` : ""}</span>` : ""}
        </div>
        ${areaBars}
      </div>
    </div>

    <div class="card" style="background:var(--bg-blue-soft);border-color:var(--border-blue);display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap">
      <div style="flex:1;min-width:260px">
        <h2 style="margin-bottom:.35rem">Human-in-the-Loop &amp; Permitted AI Algorithms</h2>
        <p style="color:var(--text-secondary);font-size:.9rem">
          Powered strictly by permitted course algorithms: <strong>Logistic Regression</strong> (ML probability matching &amp; white-box explanations) plus <strong>A* Search &amp; BFS</strong> (area-graph routing &amp; search rings). Every output is a <strong>potential lead</strong> requiring authorized human verification.
        </p>
        <div class="algo-badge-row">
          <span class="badge badge-blue">Logistic Regression</span>
          <span class="badge badge-ok">A* Search</span>
          <span class="badge badge-blue">Breadth-First Search (BFS)</span>
        </div>
      </div>
      <div class="btn-row">
        ${isAdmin() ? `<a href="#/model" class="btn btn-primary btn-sm">Open LR Model Lab</a>` : ""}
        <a href="#/areas" class="btn btn-outline btn-sm">Area Search Map</a>
        ${isAdmin() ? `<a href="#/settings" class="btn btn-outline btn-sm">Site Settings &amp; Roles</a>` : ""}
      </div>
    </div>`;

  $("#dash-quick-go").onclick = () => {
    const q = $("#dash-quick-q").value.trim();
    if (!q) { toast("Enter a short description to search.", "err"); return; }
    state.matchMode = "live";
    state.quickQuery = {
      description: q,
      kind: $("#dash-quick-kind").value,
      area: $("#dash-quick-area").value || "F-7",
      status: "lost",
    };
    location.hash = "#/matches";
  };

  $$(".dash-inspect").forEach(b => {
    b.onclick = () => {
      sessionStorage.setItem("lq-focus", b.dataset.qid);
      state.matchMode = "existing";
      location.hash = "#/matches";
    };
  });
}

/* =========================================================
   1b. MY COMPLAINTS (PUBLIC USER ONLY — OWN REPORTS ONLY)
   ========================================================= */
async function renderMyReports() {
  const view = $("#view");
  view.innerHTML = `<div class="card empty-state">Loading your complaints…</div>`;
  const data = await api("/api/my-reports");
  const rows = data.reports || [];

  view.innerHTML = `
    <div class="page-header">
      <div>
        <h1>My Submitted Complaints</h1>
        <p class="lede">You can only view and track complaints registered under your account (<code>${escapeHtml(data.username)}</code>). Authorized reviewers verify potential AI matches privately.</p>
      </div>
      <a href="#/submit" class="btn btn-primary btn-sm">+ Register New Complaint</a>
    </div>

    ${rows.length ? rows.map(r => `
      <div class="card" style="margin-bottom:.9rem">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:.75rem;flex-wrap:wrap;margin-bottom:.5rem">
          <div style="display:flex;align-items:center;gap:.5rem;flex-wrap:wrap">
            <span class="lead-id">${escapeHtml(r.report_id)}</span>
            <span class="badge ${r.status === "lost" ? "badge-danger" : "badge-ok"}">${escapeHtml(r.status.toUpperCase())} ${escapeHtml(r.kind.toUpperCase())}</span>
            ${statusBadgeHtml(r.lifecycle_status)}
          </div>
          <span class="muted" style="font-size:.8rem">${escapeHtml(r.area || "—")} · ${fmtTs(r.timestamp)}</span>
        </div>
        <p style="color:var(--text-primary);margin-bottom:.5rem">${escapeHtml(r.description)}</p>
        <div class="muted" style="font-size:.78rem">
          Contact on file: <code>${escapeHtml(r.contact_masked || "Not provided")}</code>
          ${r.category ? ` · Category: <strong>${escapeHtml(r.category)}</strong>` : ""}
          ${r.brand ? ` · Brand: <strong>${escapeHtml(r.brand)}</strong>` : ""}
        </div>
        ${r.status_history && r.status_history.length ? `
          <div class="lr-contrib-box" style="margin-top:.7rem">
            <strong style="font-size:.78rem;color:var(--navy)">Status Timeline</strong>
            <ul class="bullet-list" style="margin-top:.3rem">
              ${r.status_history.map(h => `<li><strong>${escapeHtml(String(h.status).replace(/_/g, " "))}</strong> — ${fmtTs(h.time_utc)} ${h.note ? `(${escapeHtml(h.note)})` : ""}</li>`).join("")}
            </ul>
          </div>` : ""}
      </div>`).join("") : `
      <div class="card empty-state">
        <h3>No complaints registered yet</h3>
        <p class="muted">When you submit a report while signed in, it will appear here so you can track every status update.</p>
        <a href="#/submit" class="btn btn-primary" style="margin-top:1rem">Submit a Report</a>
      </div>`}
  `;
}

/* =========================================================
   2. SUBMIT REPORT (4 SEPARATE USER-FRIENDLY FORMS)
   ========================================================= */
async function renderSubmit() {
  const view = $("#view");
  const forms = [
    { id: "missing_person", kind: "person", status: "lost", title: t("type_missing_person"), sub: t("type_missing_person_sub"), icon: "👤" },
    { id: "found_person", kind: "person", status: "found", title: t("type_found_person"), sub: t("type_found_person_sub"), icon: "🤝" },
    { id: "lost_item", kind: "item", status: "lost", title: t("type_lost_item"), sub: t("type_lost_item_sub"), icon: "🎒" },
    { id: "found_item", kind: "item", status: "found", title: t("type_found_item"), sub: t("type_found_item_sub"), icon: "📦" },
  ];
  let activeType = forms[0];
  let uploadedPhotoUrl = null;

  view.innerHTML = `
    <div class="page-header">
      <div>
        <h1>${escapeHtml(t("submit_title"))}</h1>
        <p class="lede">${escapeHtml(t("submit_lede"))}</p>
      </div>
    </div>

    <div class="type-picker" role="tablist" aria-label="Report category selection">
      ${forms.map((f, idx) => `
        <button type="button" class="type-card ${idx === 0 ? "active" : ""}" data-ftype="${f.id}">
          <div style="font-size:1.35rem">${f.icon}</div>
          <strong>${escapeHtml(f.title)}</strong>
          <span>${escapeHtml(f.sub)}</span>
        </button>`).join("")}
    </div>

    <div class="card">
      <form id="submit-form" novalidate>
        <div id="dynamic-fields"></div>

        <div class="field" style="margin-top:1rem">
          <label for="f-photo">Photograph (Optional — for human review only, no facial recognition)</label>
          <div class="upload-zone">
            <input id="f-photo" type="file" accept="image/*" style="max-width:290px" />
            <div id="photo-preview-box" class="muted" style="font-size:.82rem">Max 5 MB (JPG, PNG, WEBP)</div>
          </div>
        </div>

        <div style="margin-top:1rem">
          <label class="toggle-wrap toggle-block" for="f-consent">
            <input id="f-consent" type="checkbox" class="toggle-input" role="switch" />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>I understand AI matches are potential leads only and require authorized human verification.</span>
          </label>
        </div>

        <div class="btn-row" style="margin-top:1.2rem">
          <button type="submit" class="btn btn-primary" id="submit-btn">Submit Report &amp; Find AI Matches</button>
          <button type="button" class="btn btn-outline" id="preview-nlp-btn">Check AI Understanding (No Save)</button>
        </div>
      </form>
    </div>

    <div id="submit-nlp-out" style="margin-top:1.1rem"></div>
    <div id="submit-rank-out" style="margin-top:1.1rem"></div>
  `;

  function renderFormFields() {
    const isPerson = activeType.kind === "person";
    const nowLocal = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);
    $("#dynamic-fields").innerHTML = `
      <div class="form-grid">
        <div class="field span-3">
          <label for="f-desc">${isPerson ? "Person Description (Appearance, clothing, distinctive signs)" : "Item Description (Size, condition, distinctive marks)"} *</label>
          <textarea id="f-desc" required placeholder="${isPerson ? "e.g. Young boy aged 8 wearing a navy hoodie and black jeans near F-7..." : "e.g. Lost my black backpack (kala bag) with laptop pocket near Blue Area..."}"></textarea>
          <span class="field-hint">Write naturally in English, اردو, or Roman Urdu. Avoid typing CNIC numbers in the description.</span>
        </div>

        ${isPerson ? `
          <div class="field">
            <label for="f-age">Approximate Age (Years)</label>
            <input id="f-age" type="number" min="0" max="110" placeholder="e.g. 8" />
          </div>
          <div class="field">
            <label for="f-gender">Gender</label>
            <select id="f-gender">
              <option value="unknown">Prefer not to say / Unknown</option>
              <option value="male">Male</option>
              <option value="female">Female</option>
            </select>
          </div>
          <div class="field">
            <label for="f-clothing">Clothing Worn</label>
            <input id="f-clothing" placeholder="e.g. Blue hoodie, black jeans" />
          </div>
        ` : `
          <div class="field">
            <label for="f-category">Item Category</label>
            <select id="f-category">
              <option value="">Select category…</option>
              <option value="phone">Mobile Phone</option>
              <option value="wallet">Wallet / Purse</option>
              <option value="backpack">Backpack / Bag</option>
              <option value="laptop">Laptop</option>
              <option value="keys">Keys</option>
              <option value="watch">Watch</option>
              <option value="glasses">Glasses</option>
              <option value="hoodie">Clothing / Hoodie / Jacket</option>
              <option value="umbrella">Umbrella</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div class="field">
            <label for="f-brand">Brand / Model</label>
            <input id="f-brand" placeholder="e.g. Samsung, Apple, Skybags" />
          </div>
          <div class="field">
            <label for="f-color">Primary Colour</label>
            <input id="f-color" placeholder="e.g. Black, Dark Blue, Red" />
          </div>
        `}

        ${isPerson ? `
          <div class="field">
            <label for="f-color">Clothing / Dominant Colour</label>
            <input id="f-color" placeholder="e.g. Navy blue, White" />
          </div>
        ` : ""}

        <div class="field">
          <label for="f-area">Location / Area *</label>
          <select id="f-area">${areaOptions("F-7")}</select>
        </div>
        <div class="field">
          <label for="f-date">Date &amp; Time</label>
          <input id="f-date" type="datetime-local" value="${nowLocal}" />
        </div>
        <div class="field">
          <label for="f-contact">Secure Contact Info (Phone or Email)</label>
          <input id="f-contact" placeholder="e.g. 0300-1234567 (kept masked)" />
          <span class="field-hint">Masked automatically; revealed only to authorized reviewers upon lead approval.</span>
        </div>
      </div>`;
  }

  renderFormFields();

  $$(".type-card").forEach(card => {
    card.onclick = () => {
      $$(".type-card").forEach(c => c.classList.remove("active"));
      card.classList.add("active");
      activeType = forms.find(f => f.id === card.dataset.ftype);
      renderFormFields();
    };
  });

  $("#f-photo").onchange = async e => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    $("#photo-preview-box").textContent = "Uploading photo…";
    try {
      const out = await api("/api/upload", { method: "POST", body: fd });
      uploadedPhotoUrl = out.photo_url;
      $("#photo-preview-box").innerHTML = `
        <div style="display:flex;align-items:center;gap:.75rem">
          <img src="${escapeHtml(uploadedPhotoUrl)}" alt="Uploaded preview" class="photo-preview" />
          <span class="badge badge-ok">Photo Attached</span>
        </div>`;
    } catch (err) {
      uploadedPhotoUrl = null;
      $("#photo-preview-box").textContent = err.message;
      toast(err.message, "err");
    }
  };

  $("#preview-nlp-btn").onclick = async () => {
    const text = $("#f-desc").value.trim();
    if (!text) { toast("Please enter a description first.", "err"); return; }
    try {
      const nlp = await api("/api/analyze", { method: "POST", body: JSON.stringify({ text }) });
      $("#submit-nlp-out").innerHTML = nlpBlock(nlp);
    } catch (err) {
      toast(err.message, "err");
    }
  };

  $("#submit-form").onsubmit = async e => {
    e.preventDefault();
    const desc = $("#f-desc").value.trim();
    if (desc.length < 3) { toast("Please enter a clear description (at least 3 characters).", "err"); return; }
    if (!$("#f-consent").checked) { toast("Please confirm the human verification acknowledgement.", "err"); return; }

    const btn = $("#submit-btn");
    btn.disabled = true;
    btn.textContent = "Submitting & Matching…";

    const payload = {
      kind: activeType.kind,
      status: activeType.status,
      description: desc,
      area: $("#f-area").value,
      incident_date: $("#f-date").value || null,
      contact: $("#f-contact").value.trim(),
      color: $("#f-color")?.value.trim() || null,
      clothing: $("#f-clothing")?.value.trim() || null,
      age: $("#f-age")?.value ? Number($("#f-age").value) : null,
      gender: $("#f-gender")?.value || null,
      category: $("#f-category")?.value || null,
      brand: $("#f-brand")?.value.trim() || null,
      photo_url: uploadedPhotoUrl,
      rank_immediately: true,
      top_k: state.settings?.default_top_k || 5,
      method: "logreg",
    };

    try {
      const out = await api("/api/reports", { method: "POST", body: JSON.stringify(payload) });
      $("#submit-nlp-out").innerHTML = nlpBlock(out.nlp);
      const box = $("#submit-rank-out");
      if (isReviewer()) {
        box.innerHTML = `<h2 style="margin-bottom:.6rem">Instant Logistic Regression Leads for ${escapeHtml(out.report.report_id)}</h2>` +
          renderMatchCards(out.ranking, { allowReview: true, allowFlag: true });
        bindMatchActions(box, out.report.report_id);
        toast(`Report ${out.report.report_id} saved and matched!`, "ok");
      } else {
        box.innerHTML = `
          <div class="card" style="background:var(--ok-bg);border-color:var(--ok-border)">
            <span class="badge badge-ok" style="margin-bottom:.4rem">Complaint Registered</span>
            <h2 style="margin-bottom:.35rem">Report ID: <span class="mono">${escapeHtml(out.report.report_id)}</span></h2>
            <p style="color:var(--text-secondary);font-size:.9rem;margin-bottom:.85rem">
              Your complaint has been saved securely and queued for authorized human verification using our Logistic Regression matcher. For privacy protection, candidate matches are reviewed by authorized staff only.
            </p>
            <div class="btn-row">
              ${state.user ? `<a href="#/my-reports" class="btn btn-primary btn-sm">Track in My Complaints</a>` : `<button type="button" class="btn btn-primary btn-sm" id="post-sub-login">Sign In to Track Status</button>`}
              <a href="#/" class="btn btn-outline btn-sm">Back to Dashboard</a>
            </div>
          </div>`;
        const loginBtn = $("#post-sub-login");
        if (loginBtn) loginBtn.onclick = () => showAuthModal();
        toast(`Complaint ${out.report.report_id} registered successfully!`, "ok");
      }
      refreshNotificationsBadge();
      box.scrollIntoView({ behavior: "smooth" });
    } catch (err) {
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "Submit Report & Find AI Matches";
    }
  };
}

/* =========================================================
   3. FIND MATCHES (CENTRAL AI FEATURE)
   ========================================================= */
async function renderMatchesPage() {
  const view = $("#view");
  const demos = await api("/api/wording-demos");

  view.innerHTML = `
    <div class="page-header">
      <div>
        <h1>${escapeHtml(t("matches_title"))}</h1>
        <p class="lede">${escapeHtml(t("matches_lede"))}</p>
      </div>
    </div>

    <div class="tabs">
      <button class="tab-btn ${state.matchMode === "existing" ? "active" : ""}" id="m-tab-existing">Match Saved Report</button>
      <button class="tab-btn ${state.matchMode === "live" ? "active" : ""}" id="m-tab-live">Quick Live Search &amp; Language Demos</button>
    </div>

    <div id="m-pane-existing" class="card ${state.matchMode === "existing" ? "" : "hidden"}" style="margin-bottom:1.15rem">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.75rem;margin-bottom:.95rem;padding-bottom:.8rem;border-bottom:1px solid var(--border-light)">
        <label class="toggle-wrap toggle-ok" for="m-use-lr">
          <input id="m-use-lr" type="checkbox" class="toggle-input" role="switch" checked />
          <span class="toggle-track"><span class="toggle-thumb"></span></span>
          <span><strong>Use Logistic Regression Model</strong></span>
          <span class="toggle-state" id="m-lr-state">ON</span>
        </label>
        <span class="muted" style="font-size:.78rem">Toggle OFF to compare Hybrid Weighted Sum or TF-IDF baselines</span>
      </div>
      <div class="form-grid" style="align-items:end">
        <div class="field">
          <label for="m-kind">Category</label>
          <select id="m-kind">
            <option value="person">Missing / Found Person</option>
            <option value="item">Lost / Found Item</option>
          </select>
        </div>
        <div class="field">
          <label for="m-status">Search From</label>
          <select id="m-status">
            <option value="lost">Lost / Missing</option>
            <option value="found">Found</option>
          </select>
        </div>
        <div class="field">
          <label for="m-pick">Select Report</label>
          <select id="m-pick"></select>
        </div>
        <div class="field">
          <label for="m-area-filter">Location Filter (Optional)</label>
          <select id="m-area-filter">${areaOptions("", true)}</select>
        </div>
        <div class="field">
          <label for="m-max-km">Max Distance Radius (km)</label>
          <select id="m-max-km">
            <option value="">Any distance</option>
            <option value="5">Within 5 km</option>
            <option value="10">Within 10 km</option>
            <option value="20">Within 20 km</option>
            <option value="35">Within 35 km</option>
          </select>
        </div>
        <div class="field">
          <label for="m-method">AI Method</label>
          <select id="m-method">
            <option value="logreg">Logistic Regression (ML Model · Recommended)</option>
            <option value="hybrid">Hybrid Weighted Sum</option>
            <option value="tfidf_canonical">Synonym-Normalized TF-IDF</option>
            <option value="char_ngram">Char n-gram (Typos)</option>
            <option value="tfidf_raw">Raw TF-IDF (Baseline)</option>
          </select>
        </div>
        <div class="field">
          <label for="m-thr">LR Probability Cutoff</label>
          <select id="m-thr">
            <option value="0.35">0.35 (High Recall)</option>
            <option value="0.50" selected>0.50 (Balanced Default)</option>
            <option value="0.65">0.65 (High Precision)</option>
            <option value="0.80">0.80 (Strict Leads Only)</option>
          </select>
        </div>
      </div>
      <div class="btn-row" style="margin-top:1rem">
        <button class="btn btn-primary" id="m-run-existing">Run AI Match Ranking</button>
      </div>
    </div>

    <div id="m-pane-live" class="${state.matchMode === "live" ? "" : "hidden"}" style="margin-bottom:1.15rem">
      <div class="card" style="margin-bottom:1rem">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.75rem;margin-bottom:.85rem;padding-bottom:.7rem;border-bottom:1px solid var(--border-light)">
          <label class="toggle-wrap toggle-ok" for="live-use-lr">
            <input id="live-use-lr" type="checkbox" class="toggle-input" role="switch" checked />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span><strong>Use Logistic Regression Model</strong></span>
            <span class="toggle-state" id="live-lr-state">ON</span>
          </label>
          <span class="muted" style="font-size:.78rem">OFF switches live search to Hybrid Weighted Sum</span>
        </div>
        <div class="form-grid">
          <div class="field span-3">
            <label for="live-desc">Describe Lost/Found Person or Item (English, اردو, Roman Urdu)</label>
            <textarea id="live-desc" placeholder="e.g. Mera kala bag kho gaya hai Blue Area ke paas...">${escapeHtml(state.quickQuery?.description || "")}</textarea>
          </div>
          <div class="field">
            <label for="live-kind">Type</label>
            <select id="live-kind">
              <option value="item" ${state.quickQuery?.kind === "item" ? "selected" : ""}>Item</option>
              <option value="person" ${state.quickQuery?.kind === "person" ? "selected" : ""}>Person</option>
            </select>
          </div>
          <div class="field">
            <label for="live-status">Status</label>
            <select id="live-status">
              <option value="lost">Lost / Missing</option>
              <option value="found">Found</option>
            </select>
          </div>
          <div class="field">
            <label for="live-area">Area</label>
            <select id="live-area">${areaOptions(state.quickQuery?.area || "F-7")}</select>
          </div>
          <div class="field">
            <label for="live-km">Max Radius (km)</label>
            <select id="live-km">
              <option value="">Any distance</option>
              <option value="5">Within 5 km</option>
              <option value="15">Within 15 km</option>
              <option value="30">Within 30 km</option>
            </select>
          </div>
        </div>
        <div class="btn-row" style="margin-top:1rem">
          <button class="btn btn-primary" id="live-run">Search Matching Leads</button>
        </div>
      </div>

      <div class="grid-4">
        ${demos.cases.map(c => `
          <div class="card card-hover" style="padding:.95rem;display:flex;flex-direction:column;gap:.45rem">
            <span class="badge badge-blue" style="align-self:flex-start">${escapeHtml(c.title.split(":")[0])}</span>
            <strong style="font-size:.86rem;color:var(--navy)">${escapeHtml(c.title)}</strong>
            <p class="muted" style="font-size:.78rem">${escapeHtml(c.why)}</p>
            <button class="btn btn-outline btn-sm demo-run-btn" data-demo="${escapeHtml(c.id)}" style="margin-top:auto">Try Example</button>
          </div>`).join("")}
      </div>
    </div>

    <div id="matches-nlp"></div>
    <div id="matches-out"></div>
  `;

  $("#m-tab-existing").onclick = () => {
    state.matchMode = "existing";
    $("#m-tab-existing").classList.add("active");
    $("#m-tab-live").classList.remove("active");
    $("#m-pane-existing").classList.remove("hidden");
    $("#m-pane-live").classList.add("hidden");
  };
  $("#m-tab-live").onclick = () => {
    state.matchMode = "live";
    $("#m-tab-live").classList.add("active");
    $("#m-tab-existing").classList.remove("active");
    $("#m-pane-live").classList.remove("hidden");
    $("#m-pane-existing").classList.add("hidden");
  };

  async function loadPickList(preselectId = null) {
    const kind = $("#m-kind").value;
    const status = $("#m-status").value;
    const data = await api(`/api/reports?kind=${kind}&status=${status}&limit=80`);
    const sel = $("#m-pick");
    sel.innerHTML = data.reports.map(r =>
      `<option value="${escapeHtml(r.report_id)}">${escapeHtml(r.report_id)} — ${escapeHtml((r.description || "").slice(0, 75))}</option>`
    ).join("") || `<option value="">No reports available</option>`;
    if (preselectId) {
      const opt = [...sel.options].find(o => o.value === preselectId);
      if (opt) opt.selected = true;
    }
  }

  const focusId = sessionStorage.getItem("lq-focus");
  if (focusId) {
    sessionStorage.removeItem("lq-focus");
    state.matchMode = "existing";
    try {
      const rep = await api(`/api/reports/${encodeURIComponent(focusId)}`);
      $("#m-kind").value = rep.kind;
      $("#m-status").value = rep.status;
      await loadPickList(focusId);
    } catch {
      await loadPickList();
    }
  } else {
    await loadPickList();
  }

  $("#m-kind").onchange = () => loadPickList();
  $("#m-status").onchange = () => loadPickList();

  const mUseLr = $("#m-use-lr");
  const mMethodSel = $("#m-method");
  const mThrSel = $("#m-thr");
  const mLrState = $("#m-lr-state");
  function syncLrToggle() {
    const on = mUseLr.checked;
    mLrState.textContent = on ? "ON" : "OFF";
    if (on) {
      mMethodSel.value = "logreg";
      mMethodSel.disabled = true;
      mThrSel.disabled = false;
    } else {
      if (mMethodSel.value === "logreg") mMethodSel.value = "hybrid";
      mMethodSel.disabled = false;
      mThrSel.disabled = true;
    }
  }
  mUseLr.onchange = () => {
    syncLrToggle();
    if ($("#m-pick").value) runExisting();
  };
  mMethodSel.onchange = () => {
    mUseLr.checked = mMethodSel.value === "logreg";
    mLrState.textContent = mUseLr.checked ? "ON" : "OFF";
    mThrSel.disabled = !mUseLr.checked;
  };
  syncLrToggle();

  const liveUseLr = $("#live-use-lr");
  const liveLrState = $("#live-lr-state");
  liveUseLr.onchange = () => {
    liveLrState.textContent = liveUseLr.checked ? "ON" : "OFF";
  };

  async function runExisting() {
    const id = $("#m-pick").value;
    if (!id) return;
    const chosenMethod = mUseLr.checked ? "logreg" : mMethodSel.value;
    const params = new URLSearchParams({
      method: chosenMethod,
      top_k: state.settings?.default_top_k || 6,
      threshold: mThrSel?.value || "0.50",
    });
    if ($("#m-area-filter").value) params.set("area_filter", $("#m-area-filter").value);
    if ($("#m-max-km").value) params.set("max_km", $("#m-max-km").value);

    $("#matches-out").innerHTML = `<div class="card empty-state">Ranking AI potential leads…</div>`;
    try {
      const ranking = await api(`/api/reports/${encodeURIComponent(id)}/matches?${params}`);
      $("#matches-nlp").innerHTML = nlpBlock(ranking.nlp);
      const box = $("#matches-out");
      box.innerHTML = renderMatchCards(ranking, { allowReview: true, allowFlag: true });
      bindMatchActions(box, id);
    } catch (err) {
      toast(err.message, "err");
    }
  }

  $("#m-run-existing").onclick = runExisting;
  if (focusId) runExisting();

  async function runLive(customQuery = null) {
    const q = customQuery || {
      description: $("#live-desc").value.trim(),
      kind: $("#live-kind").value,
      status: $("#live-status").value,
      area: $("#live-area").value,
      max_km: $("#live-km").value ? Number($("#live-km").value) : null,
    };
    if (!q.description || q.description.length < 3) {
      toast("Enter at least 3 characters to search.", "err");
      return;
    }
    $("#matches-out").innerHTML = `<div class="card empty-state">Analyzing wording and ranking leads…</div>`;
    try {
      const ranking = await api("/api/preview", {
        method: "POST",
        body: JSON.stringify({
          ...q,
          top_k: state.settings?.default_top_k || 5,
          method: liveUseLr.checked ? "logreg" : "hybrid",
        }),
      });
      $("#matches-nlp").innerHTML = nlpBlock(ranking.nlp);
      $("#matches-out").innerHTML = renderMatchCards(ranking, { allowReview: false, allowFlag: false });
    } catch (err) {
      toast(err.message, "err");
    }
  }

  $("#live-run").onclick = () => runLive();
  $$(".demo-run-btn").forEach(btn => {
    btn.onclick = () => {
      const c = demos.cases.find(x => x.id === btn.dataset.demo);
      if (!c) return;
      $("#live-desc").value = c.query.description;
      $("#live-kind").value = c.query.kind;
      $("#live-status").value = c.query.status;
      if (c.query.area) $("#live-area").value = c.query.area;
      runLive(c.query);
    };
  });

  if (state.matchMode === "live" && state.quickQuery) {
    const q = state.quickQuery;
    state.quickQuery = null;
    runLive(q);
  }
}

/* =========================================================
   4. ALL REPORTS (SMART SEARCH, FILTERS, STATUS, CSV EXPORT)
   ========================================================= */
async function renderReports() {
  const view = $("#view");
  view.innerHTML = `
    <div class="page-header">
      <div>
        <h1>${escapeHtml(t("reports_title"))}</h1>
        <p class="lede">${escapeHtml(t("reports_lede"))}</p>
      </div>
      <div class="btn-row">
        <button class="btn btn-outline" id="rep-export-csv">Export Filtered CSV</button>
      </div>
    </div>

    <div class="card" style="margin-bottom:1.1rem">
      <div class="form-grid">
        <div class="field span-2">
          <label for="r-q">Smart Search (English, Urdu, Roman Urdu, Report ID, Category)</label>
          <input id="r-q" placeholder="e.g. kala bag, blue hoodie, MP-0027, Samsung…" />
        </div>
        <div class="field">
          <label for="r-kind">Type</label>
          <select id="r-kind">
            <option value="">All Types</option>
            <option value="person">Persons</option>
            <option value="item">Items</option>
          </select>
        </div>
        <div class="field">
          <label for="r-status">Report Status</label>
          <select id="r-status">
            <option value="">Lost &amp; Found</option>
            <option value="lost">Lost / Missing</option>
            <option value="found">Found</option>
          </select>
        </div>
        <div class="field">
          <label for="r-area">Location</label>
          <select id="r-area">${areaOptions("", true)}</select>
        </div>
        <div class="field">
          <label for="r-lifecycle">Case Lifecycle Status</label>
          <select id="r-lifecycle">
            <option value="">All Case Statuses</option>
            <option value="open">Open</option>
            <option value="under_review">Under Review</option>
            <option value="lead_approved">Lead Approved</option>
            <option value="resolved">Resolved</option>
            <option value="closed">Closed</option>
          </select>
        </div>
      </div>
      <div class="btn-row" style="margin-top:.85rem">
        <button class="btn btn-primary" id="r-apply">Apply Filters</button>
        <button class="btn btn-outline" id="r-reset">Reset</button>
      </div>
    </div>

    <div class="table-wrapper">
      <table>
        <thead>
          <tr>
            <th>Report ID</th>
            <th>Type</th>
            <th>Lost / Found</th>
            <th>Case Status</th>
            <th>Location</th>
            <th>Description (PII Masked)</th>
            <th>Date</th>
          </tr>
        </thead>
        <tbody id="r-rows"></tbody>
      </table>
    </div>

    <div class="pager">
      <button class="btn btn-outline btn-sm" id="r-prev">Previous</button>
      <span class="muted" id="r-page-info" style="font-size:.85rem"></span>
      <button class="btn btn-outline btn-sm" id="r-next">Next</button>
    </div>
  `;

  let page = 1;
  function getParams() {
    const p = new URLSearchParams({ page, limit: 20 });
    if ($("#r-q").value.trim()) p.set("q", $("#r-q").value.trim());
    if ($("#r-kind").value) p.set("kind", $("#r-kind").value);
    if ($("#r-status").value) p.set("status", $("#r-status").value);
    if ($("#r-area").value) p.set("area", $("#r-area").value);
    if ($("#r-lifecycle").value) p.set("lifecycle_status", $("#r-lifecycle").value);
    return p;
  }

  async function loadReports() {
    const data = await api(`/api/reports?${getParams()}`);
    const tbody = $("#r-rows");
    tbody.innerHTML = data.reports.map(r => `
      <tr class="clickable" data-rid="${escapeHtml(r.report_id)}">
        <td class="mono" style="font-weight:700;color:var(--blue)">${escapeHtml(r.report_id)}</td>
        <td>${r.kind === "person" ? "👤 Person" : "📦 Item"}</td>
        <td><span class="badge ${r.status === "lost" ? "badge-danger" : "badge-ok"}">${r.status === "lost" ? "Lost/Missing" : "Found"}</span></td>
        <td>${statusBadgeHtml(r.lifecycle_status)}</td>
        <td>${escapeHtml(r.area || "—")}</td>
        <td style="max-width:340px;color:var(--text-secondary)">${escapeHtml((r.description || "").slice(0, 120))}${r.description?.length > 120 ? "…" : ""}</td>
        <td class="muted" style="white-space:nowrap">${fmtTs(r.timestamp)}</td>
      </tr>`).join("") || `<tr><td colspan="7" class="empty-state">No reports match these filters.</td></tr>`;

    const totalPages = Math.max(1, Math.ceil(data.total / 20));
    $("#r-page-info").textContent = `Page ${data.page} of ${totalPages} · ${data.total} total reports`;
    $("#r-prev").disabled = page <= 1;
    $("#r-next").disabled = page >= totalPages;

    tbody.querySelectorAll("tr[data-rid]").forEach(tr => {
      tr.onclick = () => openReportDetailModal(tr.dataset.rid, loadReports);
    });
  }

  $("#r-apply").onclick = () => { page = 1; loadReports(); };
  $("#r-reset").onclick = () => {
    $("#r-q").value = ""; $("#r-kind").value = ""; $("#r-status").value = "";
    $("#r-area").value = ""; $("#r-lifecycle").value = "";
    page = 1; loadReports();
  };
  $("#r-q").onkeydown = e => { if (e.key === "Enter") { page = 1; loadReports(); } };
  $("#r-prev").onclick = () => { if (page > 1) { page--; loadReports(); } };
  $("#r-next").onclick = () => { page++; loadReports(); };
  $("#rep-export-csv").onclick = () => {
    const p = getParams();
    p.delete("page"); p.delete("limit");
    window.location.href = `/api/export/reports?${p}`;
  };

  await loadReports();
}

async function openReportDetailModal(reportId, onUpdated = null) {
  const rep = await api(`/api/reports/${encodeURIComponent(reportId)}`);
  const photo = rep.photo_url
    ? `<img src="${escapeHtml(rep.photo_url)}" alt="Report photo" class="photo-thumb ${shouldBlurPhoto() ? "blurred" : ""}" style="width:110px;height:110px" />`
    : "";

  openModal(`
    <div class="modal-header">
      <h2>Report ${escapeHtml(rep.report_id)}</h2>
      <button class="btn btn-outline btn-sm" id="d-close">Close</button>
    </div>
    <div style="display:flex;gap:1rem;margin-bottom:1rem">
      ${photo}
      <div>
        <div class="btn-row" style="margin-bottom:.5rem">
          <span class="badge ${rep.status === "lost" ? "badge-danger" : "badge-ok"}">${escapeHtml(rep.status.toUpperCase())} ${escapeHtml(rep.kind.toUpperCase())}</span>
          ${statusBadgeHtml(rep.lifecycle_status)}
        </div>
        <p style="font-size:.94rem;color:var(--navy)">${escapeHtml(rep.description)}</p>
      </div>
    </div>
    <div class="card" style="background:var(--bg-subtle);padding:.9rem;margin-bottom:1rem;font-size:.85rem">
      <div><strong>Area:</strong> ${escapeHtml(rep.area || "—")} · <strong>Date:</strong> ${fmtTs(rep.timestamp)}</div>
      ${rep.age != null ? `<div><strong>Age:</strong> ${rep.age} · <strong>Gender:</strong> ${escapeHtml(rep.gender || "—")}</div>` : ""}
      ${rep.category ? `<div><strong>Category:</strong> ${escapeHtml(rep.category)} · <strong>Brand:</strong> ${escapeHtml(rep.brand || "—")}</div>` : ""}
      ${rep.color ? `<div><strong>Colour:</strong> ${escapeHtml(rep.color)}</div>` : ""}
      ${rep.clothing ? `<div><strong>Clothing:</strong> ${escapeHtml(rep.clothing)}</div>` : ""}
      <div><strong>Masked Contact:</strong> <code>${escapeHtml(rep.contact_masked || "None")}</code></div>
    </div>
    ${isReviewer() ? `
      <div class="card" style="margin-bottom:1rem">
        <label for="d-status" style="font-weight:700;font-size:.82rem;display:block;margin-bottom:.4rem">Update Case Lifecycle Status (Authorized Reviewer)</label>
        <div class="btn-row">
          <select id="d-status" style="width:auto">
            ${["open", "under_review", "lead_approved", "resolved", "closed"].map(s => `<option value="${s}" ${s === rep.lifecycle_status ? "selected" : ""}>${s.replace(/_/g, " ")}</option>`).join("")}
          </select>
          <button class="btn btn-primary btn-sm" id="d-save-status">Save Status</button>
        </div>
      </div>` : ""}
    <div class="btn-row">
      <button class="btn btn-primary" id="d-find-matches">Find AI Potential Matches</button>
    </div>
  `);

  $("#d-close").onclick = closeModal;
  $("#d-find-matches").onclick = () => {
    closeModal();
    sessionStorage.setItem("lq-focus", rep.report_id);
    state.matchMode = "existing";
    location.hash = "#/matches";
  };
  if ($("#d-save-status")) {
    $("#d-save-status").onclick = async () => {
      try {
        await api(`/api/reports/${encodeURIComponent(rep.report_id)}/status`, {
          method: "PATCH",
          body: JSON.stringify({ status: $("#d-status").value, note: "Updated from report modal" }),
        });
        toast("Case status updated!", "ok");
        closeModal();
        refreshNotificationsBadge();
        if (onUpdated) onUpdated();
      } catch (err) {
        toast(err.message, "err");
      }
    };
  }
}

/* =========================================================
   5. NOTIFICATIONS
   ========================================================= */
async function renderNotifications() {
  const view = $("#view");
  view.innerHTML = `<div class="card empty-state">Loading notifications…</div>`;
  let filterUnread = false;

  async function load() {
    const data = await api("/api/notifications");
    refreshNotificationsBadge();
    const list = (data.notifications || []).filter(n => !filterUnread || !n.read);

    view.innerHTML = `
      <div class="page-header">
        <div>
          <h1>${escapeHtml(t("notif_title"))}</h1>
          <p class="lede">${escapeHtml(t("notif_lede"))}</p>
        </div>
        <div class="btn-row">
          <button class="btn btn-outline" id="n-mark-all">Mark All Read (${data.unread})</button>
        </div>
      </div>

      <div class="tabs">
        <button class="tab-btn ${!filterUnread ? "active" : ""}" id="n-tab-all">All Notifications</button>
        <button class="tab-btn ${filterUnread ? "active" : ""}" id="n-tab-unread">Unread (${data.unread})</button>
      </div>

      <div>
        ${list.length ? list.map(n => `
          <div class="notif-card ${n.read ? "" : "unread"}">
            <div>
              <div style="display:flex;align-items:center;gap:.5rem;margin-bottom:.25rem;flex-wrap:wrap">
                <strong>${escapeHtml(n.title)}</strong>
                ${n.score != null ? `<span class="badge badge-blue">${pctScore(n.score)}% Similarity</span>` : ""}
                ${!n.read ? `<span class="badge badge-warn">New</span>` : ""}
              </div>
              <p style="font-size:.88rem;color:var(--text-secondary)">${escapeHtml(n.message)}</p>
              <span class="muted" style="font-size:.76rem">${fmtTs(n.time_utc)}</span>
            </div>
            <div class="btn-row">
              ${n.query_id ? (isReviewer()
                ? `<button class="btn btn-primary btn-sm n-inspect" data-qid="${escapeHtml(n.query_id)}">Inspect Match</button>`
                : `<a href="#/my-reports" class="btn btn-primary btn-sm">View My Complaint</a>`) : ""}
              ${!n.read ? `<button class="btn btn-outline btn-sm n-read" data-nid="${escapeHtml(n.id)}">Mark Read</button>` : ""}
            </div>
          </div>`).join("") : `<div class="card empty-state">No notifications to display.</div>`}
      </div>
    `;

    $("#n-tab-all").onclick = () => { filterUnread = false; load(); };
    $("#n-tab-unread").onclick = () => { filterUnread = true; load(); };
    $("#n-mark-all").onclick = async () => {
      await api("/api/notifications/read-all", { method: "POST" });
      toast("All notifications marked as read.", "ok");
      load();
    };
    $$(".n-read").forEach(b => {
      b.onclick = async () => {
        await api(`/api/notifications/${encodeURIComponent(b.dataset.nid)}/read`, { method: "POST" });
        load();
      };
    });
    $$(".n-inspect").forEach(b => {
      b.onclick = () => {
        sessionStorage.setItem("lq-focus", b.dataset.qid);
        state.matchMode = "existing";
        location.hash = "#/matches";
      };
    });
  }
  await load();
}

/* =========================================================
   6. REVIEW CASES (AUTHORIZED REVIEWER DASHBOARD)
   ========================================================= */
async function renderReviewCases() {
  const view = $("#view");
  if (!isReviewer()) {
    view.innerHTML = `
      <div class="page-header">
        <div>
          <h1>${escapeHtml(t("review_title"))}</h1>
          <p class="lede">${escapeHtml(t("review_lede"))}</p>
        </div>
      </div>
      <div class="card empty-state" style="max-width:620px;margin:2rem auto">
        <h2>Authorized Reviewer Role Required</h2>
        <p class="muted" style="margin:.6rem 0 1.2rem">
          Approving or rejecting missing-person and lost-item leads is restricted to Authorized Reviewers and Administrators to protect privacy and prevent false identity claims.
        </p>
        <button class="btn btn-primary" id="rev-signin-btn">Sign In as Authorized Reviewer</button>
      </div>`;
    $("#rev-signin-btn").onclick = () => showAuthModal(() => renderReviewCases());
    return;
  }

  view.innerHTML = `<div class="card empty-state">Loading reviewer queue and audit log…</div>`;
  const [queueData, auditData] = await Promise.all([
    api("/api/review/queue"),
    api("/api/audit"),
  ]);

  const queue = queueData.queue || [];
  const history = (auditData.entries || []).slice().reverse();

  view.innerHTML = `
    <div class="page-header">
      <div>
        <h1>${escapeHtml(t("review_title"))}</h1>
        <p class="lede">${escapeHtml(t("review_lede"))}</p>
      </div>
      <div class="btn-row">
        <button class="btn btn-outline" id="rev-export-csv">Export Review History CSV</button>
      </div>
    </div>

    <h2 style="margin-bottom:.75rem">Pending Leads Queue (${queue.length})</h2>
    <div class="lead-list" style="margin-bottom:2rem">
      ${queue.length ? queue.map(item => `
        <div class="card" data-qpair="${escapeHtml(item.query_id)}-${escapeHtml(item.candidate_id)}">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.75rem;flex-wrap:wrap;gap:.5rem">
            <div class="btn-row">
              <span class="badge badge-blue">${escapeHtml(item.source)}</span>
              ${leadBandBadge(item.lead_band)}
            </div>
            <div class="score-pill"><strong>${pctScore(item.score)}%</strong><span>Similarity</span></div>
          </div>

          <div class="grid-2" style="margin-bottom:.85rem">
            <div class="card" style="background:var(--bg-subtle);padding:.9rem">
              <div class="mono" style="font-weight:700;color:var(--blue);margin-bottom:.3rem">QUERY · ${escapeHtml(item.query.report_id)} (${escapeHtml(item.query.status)})</div>
              <p style="font-size:.88rem">${escapeHtml(item.query.description)}</p>
              <div class="muted" style="font-size:.78rem;margin-top:.3rem">${escapeHtml(item.query.area || "—")} · ${fmtTs(item.query.timestamp)}</div>
            </div>
            <div class="card" style="background:var(--bg-subtle);padding:.9rem">
              <div class="mono" style="font-weight:700;color:var(--ok);margin-bottom:.3rem">CANDIDATE · ${escapeHtml(item.candidate.report_id)} (${escapeHtml(item.candidate.status)})</div>
              <p style="font-size:.88rem">${escapeHtml(item.candidate.description)}</p>
              <div class="muted" style="font-size:.78rem;margin-top:.3rem">${escapeHtml(item.candidate.area || "—")} · ${fmtTs(item.candidate.timestamp)}</div>
            </div>
          </div>

          <div class="details-conflict-grid" style="margin-bottom:.85rem">
            <div class="match-box">
              <h4>Matching Details</h4>
              <ul class="bullet-list">${(item.matching_details || []).map(x => `<li>${escapeHtml(x)}</li>`).join("") || "<li>Overall text similarity</li>"}</ul>
            </div>
            <div class="conflict-box">
              <h4>Conflicting Information</h4>
              <ul class="bullet-list">${(item.conflicts || []).map(x => `<li>${escapeHtml(x)}</li>`).join("") || "<li>No direct attribute conflicts detected</li>"}</ul>
            </div>
          </div>

          <div class="btn-row">
            <input class="q-note" placeholder="Reviewer verification note…" style="max-width:300px" />
            <button class="btn btn-ok btn-sm q-dec" data-qid="${escapeHtml(item.query_id)}" data-cid="${escapeHtml(item.candidate_id)}" data-score="${item.score}" data-dec="approved_as_lead">Approve Lead</button>
            <button class="btn btn-danger btn-sm q-dec" data-qid="${escapeHtml(item.query_id)}" data-cid="${escapeHtml(item.candidate_id)}" data-score="${item.score}" data-dec="rejected">Reject</button>
            <button class="btn btn-warn btn-sm q-dec" data-qid="${escapeHtml(item.query_id)}" data-cid="${escapeHtml(item.candidate_id)}" data-score="${item.score}" data-dec="needs_more_info">Request Info</button>
          </div>
          <div class="q-contact-slot" style="margin-top:.65rem"></div>
        </div>`).join("") : `<div class="card empty-state">All flagged leads have been reviewed!</div>`}
    </div>

    <h2 style="margin-bottom:.75rem">Complete Review History (${history.length})</h2>
    <div class="table-wrapper">
      <table>
        <thead>
          <tr>
            <th>Time (UTC)</th>
            <th>Reviewer</th>
            <th>Query ID</th>
            <th>Candidate ID</th>
            <th>Score</th>
            <th>Decision</th>
            <th>Note</th>
          </tr>
        </thead>
        <tbody>
          ${history.length ? history.map(e => `
            <tr>
              <td class="mono" style="font-size:.78rem;white-space:nowrap">${escapeHtml(e.time_utc)}</td>
              <td style="font-weight:600">${escapeHtml(e.reviewer)}</td>
              <td class="mono">${escapeHtml(e.query_id)}</td>
              <td class="mono">${escapeHtml(e.candidate_id)}</td>
              <td class="mono">${pctScore(e.score)}%</td>
              <td><span class="badge ${e.decision === "approved_as_lead" ? "badge-ok" : e.decision === "rejected" ? "badge-danger" : "badge-warn"}">${escapeHtml(e.decision.replace(/_/g, " "))}</span></td>
              <td class="muted">${escapeHtml(e.note || "—")}</td>
            </tr>`).join("") : `<tr><td colspan="7" class="empty-state">No review decisions recorded yet.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;

  $("#rev-export-csv").onclick = async () => {
    try {
      const res = await fetch("/api/export/audit", { headers: { Authorization: `Bearer ${state.token}` } });
      if (!res.ok) throw new Error("Export failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = "review_audit_history.csv"; a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast(err.message, "err");
    }
  };

  $$(".q-dec").forEach(btn => {
    btn.onclick = async () => {
      const card = btn.closest("[data-qpair]");
      const note = card.querySelector(".q-note")?.value || "";
      btn.disabled = true;
      try {
        const out = await api("/api/review", {
          method: "POST",
          body: JSON.stringify({
            query_id: btn.dataset.qid,
            candidate_id: btn.dataset.cid,
            score: Number(btn.dataset.score),
            decision: btn.dataset.dec,
            reviewer: state.user?.display_name || "",
            note,
          }),
        });
        toast(`Saved decision: ${out.entry.decision.replace(/_/g, " ")}`, "ok");
        refreshNotificationsBadge();
        if (out.contact) {
          card.querySelector(".q-contact-slot").innerHTML = `
            <div class="match-box">
              <h4>Contact Unlocked for Authorized Reviewer</h4>
              <div><strong>Candidate:</strong> ${escapeHtml(out.contact.value || "Not provided")} | <strong>Query:</strong> ${escapeHtml(out.contact.query_contact || "Not provided")}</div>
            </div>`;
        } else {
          renderReviewCases();
        }
      } catch (err) {
        toast(err.message, "err");
        btn.disabled = false;
      }
    };
  });
}

/* =========================================================
   7. AI PERFORMANCE & CHARTS
   ========================================================= */
function buildGroupedBarSvg(rows) {
  const width = 760, height = 280, padL = 48, padB = 46, padT = 20, padR = 20;
  const chartW = width - padL - padR;
  const chartH = height - padT - padB;
  const metrics = [
    { key: "Precision", color: "#1e3a8a", label: "Precision" },
    { key: "Recall", color: "#2563eb", label: "Recall" },
    { key: "F1", color: "#0ea5e9", label: "F1-Score" },
    { key: "MRR", color: "#059669", label: "MRR" },
  ];

  const groupW = chartW / Math.max(rows.length, 1);
  const barW = Math.min(26, (groupW - 22) / metrics.length);

  let grid = "";
  for (let p = 0; p <= 100; p += 25) {
    const y = padT + chartH - (p / 100) * chartH;
    grid += `<line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" stroke="#e2eaf4" stroke-dasharray="3,3" />
             <text x="${padL - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#64748b">${p}%</text>`;
  }

  let bars = "";
  rows.forEach((r, gi) => {
    const gx = padL + gi * groupW + (groupW - barW * metrics.length) / 2;
    const shortName = String(r.method).replace(/^\d+\.\s*/, "").replace(" (baseline)", "").replace(" (proposed)", "");
    metrics.forEach((m, mi) => {
      const val = Number(r[m.key] || 0);
      const bh = Math.max(2, val * chartH);
      const x = gx + mi * barW;
      const y = padT + chartH - bh;
      bars += `<rect x="${x}" y="${y}" width="${barW - 3}" height="${bh}" rx="3" fill="${m.color}">
                 <title>${escapeHtml(shortName)} · ${m.label}: ${(val * 100).toFixed(1)}%</title>
               </rect>`;
    });
    bars += `<text x="${padL + gi * groupW + groupW / 2}" y="${height - 16}" text-anchor="middle" font-size="11" font-weight="600" fill="#0f294a">${escapeHtml(shortName.slice(0, 22))}</text>`;
  });

  return `<svg viewBox="0 0 ${width} ${height}" style="width:100%;max-width:${width}px;height:auto">${grid}${bars}</svg>`;
}

function buildNoiseBarSvg(noise) {
  const width = 560, height = 240, padL = 135, padR = 50, padT = 16, padB = 20;
  const chartW = width - padL - padR;
  const rowH = Math.min(34, (height - padT - padB) / Math.max(noise.length, 1));
  const bars = noise.map((n, i) => {
    const y = padT + i * rowH + 6;
    const pct = Number(n.hit3 || 0);
    const w = Math.max(4, pct * chartW);
    const label = n.tag.replace(/_/g, " ");
    return `
      <text x="${padL - 10}" y="${y + 14}" text-anchor="end" font-size="11.5" font-weight="600" fill="#0f294a">${escapeHtml(label)}</text>
      <rect x="${padL}" y="${y}" width="${chartW}" height="18" rx="5" fill="#eff6ff" />
      <rect x="${padL}" y="${y}" width="${w}" height="18" rx="5" fill="${pct >= 0.85 ? "#2563eb" : "#d97706"}" />
      <text x="${padL + chartW + 8}" y="${y + 13}" font-size="11" font-weight="700" fill="#0f294a">${(pct * 100).toFixed(1)}%</text>
    `;
  }).join("");
  return `<svg viewBox="0 0 ${width} ${height}" style="width:100%;max-width:${width}px;height:auto">${bars}</svg>`;
}

async function renderPerformance() {
  const view = $("#view");
  view.innerHTML = `<div class="card empty-state">Loading AI evaluation metrics…</div>`;
  const data = await api("/api/metrics");

  if (!data.available) {
    view.innerHTML = `<div class="card empty-state"><h3>Evaluation results not found</h3><p>Run <code>python evaluate.py</code> to generate metrics.</p></div>`;
    return;
  }

  let subset = "all";
  function draw() {
    const rows = (data.rows || []).filter(r => r.subset === subset);
    const mainMethods = rows.filter(r => !String(r.method).includes("ablation"));
    const ablations = rows.filter(r => String(r.method).includes("ablation"));
    const hybrid = mainMethods.find(r => String(r.method).includes("Logistic Regression"))
      || mainMethods.find(r => String(r.method).includes("Hybrid"))
      || mainMethods[mainMethods.length - 1];

    view.innerHTML = `
      <div class="page-header">
        <div>
          <h1>${escapeHtml(t("perf_title"))}</h1>
          <p class="lede">${escapeHtml(t("perf_lede"))}</p>
        </div>
        <div class="tabs" style="margin-bottom:0">
          ${["all", "item", "person"].map(s => `<button class="tab-btn perf-sub ${subset === s ? "active" : ""}" data-sub="${s}">${s === "all" ? "All Reports" : s === "item" ? "Items" : "Persons"}</button>`).join("")}
        </div>
      </div>

      <div class="card" style="margin-bottom:1.25rem;background:var(--bg-blue-soft);border-color:var(--border-blue)">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.75rem">
          <div>
            <strong style="color:var(--navy)">Core Algorithms Used (Permitted List)</strong>
            <div class="algo-badge-row">
              <span class="badge badge-blue">Machine Learning: Logistic Regression</span>
              <span class="badge badge-ok">Pathfinding: A* Search</span>
              <span class="badge badge-blue">Pathfinding: Breadth-First Search (BFS)</span>
            </div>
          </div>
          <a href="#/model" class="btn btn-primary btn-sm">Inspect Weights, ROC &amp; Simulator →</a>
        </div>
      </div>

      ${hybrid ? `
        <div class="stat-grid-6" style="grid-template-columns:repeat(5,minmax(0,1fr));margin-bottom:1.25rem">
          <div class="stat-card"><div class="stat-label">Precision (Top-1)</div><div class="stat-value">${(Number(hybrid.Precision || hybrid["Hit@1"]) * 100).toFixed(1)}%</div></div>
          <div class="stat-card"><div class="stat-label">Recall (Top-5)</div><div class="stat-value">${(Number(hybrid.Recall || hybrid["Hit@5"]) * 100).toFixed(1)}%</div></div>
          <div class="stat-card"><div class="stat-label">F1-Score</div><div class="stat-value">${(Number(hybrid.F1 || 0) * 100).toFixed(1)}%</div></div>
          <div class="stat-card"><div class="stat-label">Hit@3</div><div class="stat-value">${(Number(hybrid["Hit@3"]) * 100).toFixed(1)}%</div></div>
          <div class="stat-card"><div class="stat-label">MRR</div><div class="stat-value">${Number(hybrid.MRR).toFixed(3)}</div></div>
        </div>` : ""}

      <div class="grid-2" style="margin-bottom:1.25rem">
        <div class="card">
          <h2 style="margin-bottom:.3rem">Precision, Recall, F1 &amp; MRR Comparison</h2>
          <p class="muted" style="font-size:.82rem;margin-bottom:.75rem">Synthetic ground-truth evaluation comparing baseline models to our Hybrid AI.</p>
          <div class="chart-wrap">${buildGroupedBarSvg(mainMethods)}</div>
          <div class="chart-legend">
            <span class="legend-item"><span class="legend-swatch" style="background:#1e3a8a"></span>Precision</span>
            <span class="legend-item"><span class="legend-swatch" style="background:#2563eb"></span>Recall</span>
            <span class="legend-item"><span class="legend-swatch" style="background:#0ea5e9"></span>F1-Score</span>
            <span class="legend-item"><span class="legend-swatch" style="background:#059669"></span>MRR</span>
          </div>
        </div>

        <div class="card">
          <h2 style="margin-bottom:.3rem">Noise Robustness (Hit@3 by Challenge)</h2>
          <p class="muted" style="font-size:.82rem;margin-bottom:.75rem">How Hybrid AI performs on Roman Urdu, synonyms, typos, and colour confusion.</p>
          <div class="chart-wrap">${buildNoiseBarSvg(data.noise_breakdown || [])}</div>
        </div>
      </div>

      <div class="card" style="margin-bottom:1.25rem">
        <h2 style="margin-bottom:.75rem">Detailed Evaluation &amp; Ablation Results</h2>
        <div class="table-wrapper">
          <table>
            <thead>
              <tr>
                <th>Method</th>
                <th>Precision (P@1)</th>
                <th>Recall (R@5)</th>
                <th>F1-Score</th>
                <th>Hit@1</th>
                <th>Hit@3</th>
                <th>Hit@5</th>
                <th>MRR</th>
              </tr>
            </thead>
            <tbody>
              ${rows.map(r => {
                const isHyb = String(r.method).includes("Logistic Regression") || (String(r.method).includes("Hybrid") && !String(r.method).includes("without"));
                return `<tr class="${isHyb ? "hl" : ""}">
                  <td>${escapeHtml(r.method)}</td>
                  <td class="mono">${(Number(r.Precision ?? r["Hit@1"]) * 100).toFixed(1)}%</td>
                  <td class="mono">${(Number(r.Recall ?? r["Hit@5"]) * 100).toFixed(1)}%</td>
                  <td class="mono">${(Number(r.F1 ?? 0) * 100).toFixed(1)}%</td>
                  <td class="mono">${Number(r["Hit@1"]).toFixed(3)}</td>
                  <td class="mono">${Number(r["Hit@3"]).toFixed(3)}</td>
                  <td class="mono">${Number(r["Hit@5"]).toFixed(3)}</td>
                  <td class="mono">${Number(r.MRR).toFixed(3)}</td>
                </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
        ${ablations.length ? `<p class="muted" style="font-size:.8rem;margin-top:.75rem">Note: Evaluation uses template-generated synthetic reports to compare relative component impact; real-world accuracy requires validated operational data.</p>` : ""}
      </div>
    `;

    $$(".perf-sub").forEach(b => {
      b.onclick = () => { subset = b.dataset.sub; draw(); };
    });
  }
  draw();
}

/* =========================================================
   7b. LOGISTIC REGRESSION MODEL LAB (#/model)
   ========================================================= */
function buildRocSvg(points, auc) {
  const w = 440, h = 250, pad = 42;
  const cw = w - pad * 2, ch = h - pad - 20;
  const pts = (points || []).map(p => `${(pad + p.fpr * cw).toFixed(1)},${(20 + (1 - p.tpr) * ch).toFixed(1)}`).join(" ");
  return `<svg viewBox="0 0 ${w} ${h}" style="width:100%;max-width:${w}px;height:auto">
    <rect x="${pad}" y="20" width="${cw}" height="${ch}" fill="#f8fafd" stroke="#cbd8ea" />
    <line x1="${pad}" y1="${20 + ch}" x2="${pad + cw}" y2="20" stroke="#94a3b8" stroke-dasharray="4,4" />
    <polyline fill="none" stroke="#2563eb" stroke-width="2.8" points="${pts}" />
    <text x="${pad + cw / 2}" y="${h - 8}" text-anchor="middle" font-size="11" fill="#475569">False Positive Rate (1 - Specificity)</text>
    <text x="14" y="${20 + ch / 2}" text-anchor="middle" font-size="11" fill="#475569" transform="rotate(-90 14 ${20 + ch / 2})">True Positive Rate</text>
    <text x="${pad + cw - 8}" y="${20 + ch - 12}" text-anchor="end" font-size="11.5" font-weight="700" fill="#0f294a">AUC = ${Number(auc || 0).toFixed(3)}</text>
  </svg>`;
}

function buildCoefSvg(coefs) {
  const rows = coefs || [];
  const rowH = 26;
  const h = 28 + rows.length * rowH;
  const w = 520, labelW = 195, barArea = 250, mid = labelW + barArea / 2;
  const maxAbs = Math.max(...rows.map(r => Math.abs(r.coef)), 0.5);
  const items = rows.map((r, i) => {
    const y = 14 + i * rowH;
    const len = (Math.abs(r.coef) / maxAbs) * (barArea / 2 - 6);
    const isPos = r.coef >= 0;
    const x = isPos ? mid : mid - len;
    return `
      <text x="${labelW - 8}" y="${y + 14}" text-anchor="end" font-size="10.5" font-weight="600" fill="#0f294a">${escapeHtml(r.label.slice(0, 28))}</text>
      <rect x="${x}" y="${y + 3}" width="${Math.max(2, len)}" height="14" rx="3" fill="${isPos ? "#059669" : "#dc2626"}" />
      <text x="${labelW + barArea + 8}" y="${y + 14}" font-size="10.5" font-family="monospace" font-weight="700" fill="${isPos ? "#065f46" : "#991b1b"}">${isPos ? "+" : ""}${r.coef.toFixed(2)}</text>
    `;
  }).join("");
  return `<svg viewBox="0 0 ${w} ${h}" style="width:100%;max-width:${w}px;height:auto">
    <line x1="${mid}" y1="6" x2="${mid}" y2="${h - 8}" stroke="#64748b" stroke-dasharray="3,3" />
    ${items}
  </svg>`;
}

async function renderModelLab() {
  const view = $("#view");
  view.innerHTML = `<div class="card empty-state">Loading Logistic Regression Model Lab…</div>`;
  const info = await api("/api/model/info");

  if (!info.available) {
    view.innerHTML = `<div class="card empty-state"><h3>Model Not Trained Yet</h3><p>Run <code>python evaluate.py</code> or click Retrain as a reviewer to train the Logistic Regression model.</p></div>`;
    return;
  }

  const tm = info.test_metrics;
  const cm = tm.confusion_matrix;
  const tr = info.test_ranking?.all || {};
  const sweep = info.threshold_sweep || [];
  let selectedThr = 0.50;

  view.innerHTML = `
    <div class="page-header">
      <div>
        <h1>${escapeHtml(t("model_title"))}</h1>
        <p class="lede">${escapeHtml(t("model_lede"))}</p>
        <div class="algo-badge-row">
          <span class="badge badge-blue">Algorithm: ${escapeHtml(info.algorithm)}</span>
          <span class="badge badge-ok">Permitted Category: ${escapeHtml(info.permitted_category)}</span>
          <span class="badge badge-gray">Trained: ${fmtTs(info.trained_at)}</span>
        </div>
      </div>
      <div class="btn-row">
        <a href="#/matches" class="btn btn-primary btn-sm">Use Model in Matcher</a>
      </div>
    </div>

    <div class="stat-grid-6" style="margin-bottom:1.25rem">
      <div class="stat-card"><div class="stat-label">ROC-AUC (Test)</div><div class="stat-value">${tm.roc_auc.toFixed(3)}</div></div>
      <div class="stat-card"><div class="stat-label">Accuracy</div><div class="stat-value">${(tm.accuracy * 100).toFixed(1)}%</div></div>
      <div class="stat-card"><div class="stat-label">Precision</div><div class="stat-value">${(tm.precision * 100).toFixed(1)}%</div></div>
      <div class="stat-card"><div class="stat-label">Recall</div><div class="stat-value">${(tm.recall * 100).toFixed(1)}%</div></div>
      <div class="stat-card"><div class="stat-label">F1-Score</div><div class="stat-value">${(tm.f1 * 100).toFixed(1)}%</div></div>
      <div class="stat-card"><div class="stat-label">Test Hit@3 / MRR</div><div class="stat-value" style="font-size:1.25rem">${(Number(tr["Hit@3"] || 0) * 100).toFixed(0)}% / ${Number(tr.MRR || 0).toFixed(2)}</div></div>
    </div>

    <div class="grid-2" style="margin-bottom:1.25rem">
      <div class="card">
        <h2 style="margin-bottom:.25rem">Learned Standardized Weights (w<sub>i</sub>)</h2>
        <p class="muted" style="font-size:.82rem;margin-bottom:.65rem">Green increases match probability; red penalizes conflicting pairs. Intercept <code>b = ${info.intercept}</code>.</p>
        ${buildCoefSvg(info.coefficients)}
      </div>
      <div class="card">
        <h2 style="margin-bottom:.25rem">ROC Curve (Held-Out Test Queries)</h2>
        <p class="muted" style="font-size:.82rem;margin-bottom:.65rem">Leak-free query-level split: ${info.dataset.train_queries} train queries (${info.dataset.train_pairs} pairs) · ${info.dataset.test_queries} test queries (${info.dataset.test_pairs} pairs).</p>
        ${buildRocSvg(info.roc_curve, tm.roc_auc)}
      </div>
    </div>

    <div class="grid-2" style="margin-bottom:1.25rem">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.65rem;flex-wrap:wrap;gap:.5rem">
          <h2>Confusion Matrix &amp; Threshold Tuner</h2>
          <span class="badge badge-blue" id="thr-badge">Threshold: 0.50</span>
        </div>
        <div class="sim-slider-row" style="grid-template-columns:120px 1fr 56px;margin-bottom:.9rem">
          <label for="lr-thr-slider"><strong>Cutoff (τ)</strong></label>
          <input type="range" id="lr-thr-slider" min="0.20" max="0.85" step="0.05" value="0.50" />
          <span class="mono" id="lr-thr-val">0.50</span>
        </div>
        <div id="cm-slot"></div>
      </div>

      <div class="card">
        <h2 style="margin-bottom:.3rem">Interactive "What-If" Probability Simulator</h2>
        <p class="muted" style="font-size:.82rem;margin-bottom:.75rem">Move the sliders to feed pairwise features into the live Logistic Regression equation.</p>
        <div class="sim-prob-display">
          <div style="font-size:.76rem;font-weight:700;color:var(--blue);text-transform:uppercase">Predicted Match Probability</div>
          <div class="sim-prob-value" id="sim-prob">—</div>
          <div id="sim-meta" class="muted" style="font-size:.8rem;margin-top:.25rem">Adjust any slider to compute P(match).</div>
        </div>
        <div class="sim-slider-row"><label>Normalized Text</label><input type="range" class="sim-in" data-k="text_canon" min="0" max="1" step="0.05" value="0.55" /><span class="mono">0.55</span></div>
        <div class="sim-slider-row"><label>Char n-gram (Typos)</label><input type="range" class="sim-in" data-k="text_char" min="0" max="1" step="0.05" value="0.50" /><span class="mono">0.50</span></div>
        <div class="sim-slider-row"><label>Colour + Item Pairs</label><input type="range" class="sim-in" data-k="entity_pairs" min="0" max="1" step="0.05" value="0.80" /><span class="mono">0.80</span></div>
        <div class="sim-slider-row"><label>Colour Overlap</label><input type="range" class="sim-in" data-k="entity_colors" min="0" max="1" step="0.05" value="1.00" /><span class="mono">1.00</span></div>
        <div class="sim-slider-row"><label>Structured Attributes</label><input type="range" class="sim-in" data-k="attr_sim" min="0" max="1" step="0.05" value="0.85" /><span class="mono">0.85</span></div>
        <div class="sim-slider-row"><label>Location Proximity</label><input type="range" class="sim-in" data-k="spatial_sim" min="0" max="1" step="0.05" value="0.90" /><span class="mono">0.90</span></div>
        <div class="sim-slider-row"><label>Timeline Plausibility</label><input type="range" class="sim-in" data-k="temporal_sim" min="0" max="1" step="0.05" value="0.75" /><span class="mono">0.75</span></div>
        <div style="display:flex;gap:.75rem;flex-wrap:wrap;margin-top:.7rem">
          <label class="toggle-wrap toggle-ok">
            <input type="checkbox" class="toggle-input sim-chk" role="switch" data-k="same_area" checked />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>Exact Same Area</span>
          </label>
          <label class="toggle-wrap toggle-danger">
            <input type="checkbox" class="toggle-input sim-chk" role="switch" data-k="color_conflict" />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>Colour Conflict</span>
          </label>
          <label class="toggle-wrap toggle-danger">
            <input type="checkbox" class="toggle-input sim-chk" role="switch" data-k="gender_conflict" />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>Gender Conflict</span>
          </label>
        </div>
        <div class="sim-slider-row" style="margin-top:.6rem"><label>Normalized Age Gap</label><input type="range" class="sim-in" data-k="age_gap_norm" min="0" max="1" step="0.05" value="0.00" /><span class="mono">0.00</span></div>
      </div>
    </div>

    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:.75rem;margin-bottom:.65rem">
        <div>
          <h2>Retrain Logistic Regression (Human-in-the-Loop Feedback)</h2>
          <p class="muted" style="font-size:.82rem">Synthetic pairs: ${info.dataset.synthetic_positives} positive / ${info.dataset.synthetic_negatives} negative · Reviewer feedback pairs included: ${info.dataset.feedback_positives + info.dataset.feedback_negatives}.</p>
        </div>
        ${isAdmin() ? `<span class="badge badge-ok">Admin Authorized to Retrain</span>` : `<span class="badge badge-warn">Administrator login required to retrain</span>`}
      </div>
      <div class="form-grid" style="align-items:end">
        <div class="field">
          <label for="rt-c">Regularization (C)</label>
          <select id="rt-c">
            <option value="0.25">0.25 (Stronger L2 penalty)</option>
            <option value="1.0" selected>1.0 (Balanced default)</option>
            <option value="3.0">3.0 (Lighter penalty)</option>
            <option value="10.0">10.0 (Fit tightly)</option>
          </select>
        </div>
        <div class="field">
          <label for="rt-neg">Negatives per Positive</label>
          <select id="rt-neg">
            <option value="3">3 negatives</option>
            <option value="4" selected>4 negatives (default)</option>
            <option value="6">6 negatives</option>
          </select>
        </div>
        <div class="field">
          <label class="toggle-wrap toggle-block toggle-ok" for="rt-fb">
            <input type="checkbox" id="rt-fb" class="toggle-input" role="switch" checked />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>Include approved/rejected review decisions</span>
          </label>
        </div>
      </div>
      <div class="btn-row" style="margin-top:.85rem">
        <button class="btn btn-primary" id="rt-btn" ${isAdmin() ? "" : "disabled"}>Retrain Logistic Regression Model</button>
      </div>
    </div>
  `;

  function drawCm(thr) {
    const row = sweep.find(s => Math.abs(s.threshold - thr) < 0.03) || {
      tp: cm.tp, fp: cm.fp, fn: cm.fn, tn: cm.tn,
      precision: tm.precision, recall: tm.recall, f1: tm.f1, accuracy: tm.accuracy,
    };
    $("#thr-badge").textContent = `Threshold: ${thr.toFixed(2)}`;
    $("#lr-thr-val").textContent = thr.toFixed(2);
    $("#cm-slot").innerHTML = `
      <div class="cm-grid">
        <div></div>
        <div class="cm-hdr">Predicted Match</div>
        <div class="cm-hdr">Predicted No Match</div>
        <div class="cm-hdr">Actual Match</div>
        <div class="cm-cell cm-ok"><strong>${row.tp}</strong><span>True Positive (TP)</span></div>
        <div class="cm-cell cm-err"><strong>${row.fn}</strong><span>False Negative (FN)</span></div>
        <div class="cm-hdr">Actual No Match</div>
        <div class="cm-cell cm-err"><strong>${row.fp}</strong><span>False Positive (FP)</span></div>
        <div class="cm-cell cm-ok"><strong>${row.tn}</strong><span>True Negative (TN)</span></div>
      </div>
      <div style="display:flex;gap:.85rem;flex-wrap:wrap;margin-top:.8rem;font-size:.82rem">
        <span><strong>Precision:</strong> ${(row.precision * 100).toFixed(1)}%</span>
        <span><strong>Recall:</strong> ${(row.recall * 100).toFixed(1)}%</span>
        <span><strong>F1:</strong> ${(row.f1 * 100).toFixed(1)}%</span>
        <span><strong>Accuracy:</strong> ${(row.accuracy * 100).toFixed(1)}%</span>
      </div>`;
  }
  drawCm(selectedThr);

  $("#lr-thr-slider").oninput = (e) => {
    selectedThr = Number(e.target.value);
    drawCm(selectedThr);
    runSim();
  };

  async function runSim() {
    const features = {};
    $$(".sim-in").forEach(inp => {
      const val = Number(inp.value);
      features[inp.dataset.k] = val;
      if (inp.nextElementSibling) inp.nextElementSibling.textContent = val.toFixed(2);
    });
    $$(".sim-chk").forEach(chk => {
      features[chk.dataset.k] = chk.checked ? 1.0 : 0.0;
    });
    try {
      const out = await api("/api/model/predict", {
        method: "POST",
        body: JSON.stringify({ features, threshold: selectedThr }),
      });
      $("#sim-prob").textContent = `${(out.probability * 100).toFixed(1)}%`;
      $("#sim-prob").style.color = out.prediction_label === "likely_match" ? "var(--ok)" : out.prediction_label === "possible_lead" ? "var(--warn)" : "var(--danger)";
      $("#sim-meta").innerHTML = `<span class="badge ${out.prediction_label === "likely_match" ? "badge-ok" : out.prediction_label === "possible_lead" ? "badge-warn" : "badge-danger"}">${escapeHtml(out.prediction_label.replace(/_/g, " "))}</span> · logit z = <code>${out.logit.toFixed(2)}</code> (cutoff ${selectedThr.toFixed(2)})`;
    } catch { /* ignore transient */ }
  }
  $$(".sim-in, .sim-chk").forEach(el => { el.oninput = runSim; el.onchange = runSim; });
  runSim();

  const rtBtn = $("#rt-btn");
  if (rtBtn && isAdmin()) {
    rtBtn.onclick = async () => {
      rtBtn.disabled = true;
      rtBtn.textContent = "Retraining Logistic Regression…";
      try {
        const res = await api("/api/model/retrain", {
          method: "POST",
          body: JSON.stringify({
            C: Number($("#rt-c").value),
            neg_per_pos: Number($("#rt-neg").value),
            include_feedback: $("#rt-fb").checked,
          }),
        });
        toast(`Model retrained! Test ROC-AUC: ${res.test_metrics.roc_auc.toFixed(3)}, F1: ${res.test_metrics.f1.toFixed(3)}`, "ok");
        renderModelLab();
      } catch (err) {
        toast(err.message, "err");
        rtBtn.disabled = false;
        rtBtn.textContent = "Retrain Logistic Regression Model";
      }
    };
  }
}

/* =========================================================
   7c. AREA SEARCH EXPLORER — A* & BFS (#/areas)
   ========================================================= */
async function renderAreaSearch() {
  const view = $("#view");
  view.innerHTML = `<div class="card empty-state">Loading Islamabad / Rawalpindi area graph…</div>`;
  const graph = await api("/api/search/graph");
  const nodes = graph.nodes || [];
  const edges = graph.edges || [];

  const lats = nodes.map(n => n.lat);
  const lons = nodes.map(n => n.lon);
  const minLat = Math.min(...lats), maxLat = Math.max(...lats);
  const minLon = Math.min(...lons), maxLon = Math.max(...lons);
  const W = 760, H = 430, PAD = 48;
  const proj = (n) => ({
    x: PAD + ((n.lon - minLon) / Math.max(maxLon - minLon, 0.01)) * (W - PAD * 2),
    y: PAD + (1 - (n.lat - minLat) / Math.max(maxLat - minLat, 0.01)) * (H - PAD * 2),
  });
  const posMap = {};
  nodes.forEach(n => { posMap[n.id] = proj(n); });

  view.innerHTML = `
    <div class="page-header">
      <div>
        <h1>${escapeHtml(t("areas_title"))}</h1>
        <p class="lede">${escapeHtml(t("areas_lede"))}</p>
        <div class="algo-badge-row">
          <span class="badge badge-ok">A* Search (Haversine Heuristic)</span>
          <span class="badge badge-blue">Breadth-First Search (BFS)</span>
        </div>
      </div>
    </div>

    <div class="card" style="margin-bottom:1.15rem">
      <div class="form-grid" style="align-items:end">
        <div class="field">
          <label for="ar-start">Start Area (Lost / Origin)</label>
          <select id="ar-start">${areaOptions("F-7")}</select>
        </div>
        <div class="field">
          <label for="ar-goal">Goal Area (Found / Target)</label>
          <select id="ar-goal">${areaOptions("Bahria Town Phase 4")}</select>
        </div>
        <div class="field">
          <label for="ar-hops">BFS Search Ring Depth</label>
          <select id="ar-hops">
            <option value="1">1 hop (Direct neighbors)</option>
            <option value="2" selected>2 hops (Nearby sectors)</option>
            <option value="3">3 hops (Extended region)</option>
          </select>
        </div>
      </div>
      <div class="btn-row" style="margin-top:.85rem;justify-content:space-between;align-items:center">
        <div style="display:flex;align-items:center;gap:.85rem;flex-wrap:wrap">
          <div class="seg-toggle" role="group" aria-label="Path algorithm toggle" id="ar-algo-toggle">
            <button type="button" class="active" data-algo="both">Compare Both</button>
            <button type="button" data-algo="astar">A* Only</button>
            <button type="button" data-algo="bfs">BFS Only</button>
          </div>
          <label class="toggle-wrap" for="ar-show-rings">
            <input id="ar-show-rings" type="checkbox" class="toggle-input" role="switch" checked />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>Show BFS Search Rings</span>
          </label>
        </div>
        <button class="btn btn-primary" id="ar-run">Run A* &amp; BFS Search</button>
      </div>
    </div>

    <div class="grid-2" style="margin-bottom:1.15rem;align-items:start">
      <div class="card">
        <h2 style="margin-bottom:.45rem">Islamabad / Rawalpindi Area Graph</h2>
        <div class="map-svg-wrap" id="ar-map"></div>
        <div class="chart-legend">
          <span class="legend-item"><span class="legend-swatch" style="background:#059669"></span>A* Shortest Path</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#2563eb"></span>BFS Fewest-Hops Path</span>
          <span class="legend-item"><span class="legend-swatch" style="background:#f59e0b"></span>BFS Expanding Ring</span>
        </div>
      </div>

      <div>
        <div class="card" style="margin-bottom:1rem" id="ar-results"></div>
        <div class="card" id="ar-rings"></div>
      </div>
    </div>
  `;

  function edgeKey(a, b) { return a < b ? `${a}|${b}` : `${b}|${a}`; }

  function drawMap(astarRes, bfsRes, ringSet) {
    const aEdges = new Set();
    const bEdges = new Set();
    if (astarRes?.path) {
      for (let i = 0; i < astarRes.path.length - 1; i++) aEdges.add(edgeKey(astarRes.path[i], astarRes.path[i + 1]));
    }
    if (bfsRes?.path) {
      for (let i = 0; i < bfsRes.path.length - 1; i++) bEdges.add(edgeKey(bfsRes.path[i], bfsRes.path[i + 1]));
    }
    const edgeSvg = edges.map(e => {
      const p1 = posMap[e.source], p2 = posMap[e.target];
      const k = edgeKey(e.source, e.target);
      const isA = aEdges.has(k), isB = bEdges.has(k);
      const stroke = isA ? "#059669" : isB ? "#2563eb" : "#cbd8ea";
      const sw = isA ? 3.8 : isB ? 3.0 : 1.4;
      const dash = (!isA && isB) ? 'stroke-dasharray="5,4"' : "";
      return `<line x1="${p1.x.toFixed(1)}" y1="${p1.y.toFixed(1)}" x2="${p2.x.toFixed(1)}" y2="${p2.y.toFixed(1)}" stroke="${stroke}" stroke-width="${sw}" ${dash} />`;
    }).join("");

    const start = $("#ar-start").value;
    const goal = $("#ar-goal").value;
    const nodeSvg = nodes.map(n => {
      const p = posMap[n.id];
      const isEndpoint = n.id === start || n.id === goal;
      const inA = astarRes?.path?.includes(n.id);
      const inRing = ringSet.has(n.id);
      const fill = n.id === start ? "#059669" : n.id === goal ? "#dc2626" : inA ? "#10b981" : inRing ? "#f59e0b" : "#1e3a8a";
      const r = isEndpoint ? 9 : inA ? 7 : 5.5;
      return `<g class="map-node" data-area="${escapeHtml(n.id)}">
        <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${r}" fill="${fill}" stroke="#ffffff" stroke-width="2">
          <title>${escapeHtml(n.id)} — ${n.counts.total} reports (${n.counts.lost} lost / ${n.counts.found} found)</title>
        </circle>
        <text x="${(p.x + 8).toFixed(1)}" y="${(p.y + 4).toFixed(1)}" font-size="9.5" font-weight="${isEndpoint ? 800 : 600}" fill="#0f294a">${escapeHtml(n.id)}</text>
      </g>`;
    }).join("");

    $("#ar-map").innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">${edgeSvg}${nodeSvg}</svg>`;
    $$(".map-node").forEach(g => {
      g.onclick = () => {
        $("#ar-goal").value = g.dataset.area;
        runSearch();
      };
    });
  }

  let arAlgoMode = "both";

  async function runSearch() {
    const start = $("#ar-start").value;
    const goal = $("#ar-goal").value;
    const maxHops = Number($("#ar-hops").value);
    const showRings = $("#ar-show-rings").checked;
    const [pathRes, ringRes] = await Promise.all([
      api(`/api/search/path?start=${encodeURIComponent(start)}&goal=${encodeURIComponent(goal)}&algo=both`),
      api(`/api/search/nearby?area=${encodeURIComponent(start)}&max_hops=${maxHops}`),
    ]);
    const a = arAlgoMode === "bfs" ? null : pathRes.astar;
    const b = arAlgoMode === "astar" ? null : pathRes.bfs;
    const ringSet = new Set();
    if (showRings) {
      (ringRes.rings || []).forEach(r => r.areas.forEach(item => ringSet.add(item.area)));
    }
    drawMap(a, b, ringSet);

    const aRow = `<tr class="hl"><td><span class="badge badge-ok">A* Search</span></td><td class="mono">${pathRes.astar.total_km} km</td><td class="mono">${pathRes.astar.hops}</td><td class="mono">${pathRes.astar.nodes_explored}</td></tr>`;
    const bRow = `<tr><td><span class="badge badge-blue">BFS</span></td><td class="mono">${pathRes.bfs.total_km} km</td><td class="mono">${pathRes.bfs.hops}</td><td class="mono">${pathRes.bfs.nodes_explored}</td></tr>`;

    $("#ar-results").innerHTML = `
      <h2 style="margin-bottom:.55rem">Algorithm Comparison</h2>
      <div class="table-wrapper" style="margin-bottom:.6rem">
        <table>
          <thead><tr><th>Algorithm</th><th>Distance</th><th>Hops</th><th>Explored</th></tr></thead>
          <tbody>
            ${a ? aRow : ""}${b ? bRow : ""}
          </tbody>
        </table>
      </div>
      ${a ? `<div style="font-size:.82rem;margin-bottom:.3rem"><strong>A* Path:</strong> <span class="mono">${escapeHtml(a.path.join(" → "))}</span></div>` : ""}
      ${b ? `<div style="font-size:.82rem"><strong>BFS Path:</strong> <span class="mono">${escapeHtml(b.path.join(" → "))}</span></div>` : ""}
      <div class="muted" style="font-size:.76rem;margin-top:.45rem">Straight-line Haversine distance: ${pathRes.astar.straight_line_km} km</div>
    `;

    $("#ar-rings").classList.toggle("hidden", !showRings);
    $("#ar-rings").innerHTML = `
      <h2 style="margin-bottom:.55rem">BFS Expanding Search Rings (${escapeHtml(start)})</h2>
      ${(ringRes.rings || []).map(ring => `
        <div style="margin-bottom:.65rem">
          <div style="font-size:.8rem;font-weight:700;color:var(--navy);margin-bottom:.3rem">
            Hop ${ring.hop} · ${ring.total_reports} active reports
          </div>
          <div class="chips">
            ${ring.areas.map(it => `<span class="ring-pill">${escapeHtml(it.area)} <span class="mono" style="color:var(--blue)">${it.report_count}</span></span>`).join("")}
          </div>
        </div>`).join("")}
    `;
  }

  $$("#ar-algo-toggle button").forEach(btn => {
    btn.onclick = () => {
      arAlgoMode = btn.dataset.algo;
      $$("#ar-algo-toggle button").forEach(x => x.classList.toggle("active", x === btn));
      runSearch();
    };
  });
  $("#ar-show-rings").onchange = runSearch;
  $("#ar-run").onclick = runSearch;
  $("#ar-start").onchange = runSearch;
  $("#ar-goal").onchange = runSearch;
  $("#ar-hops").onchange = runSearch;
  runSearch();
}

/* =========================================================
   8. SETTINGS & PRIVACY CONTROLS
   ========================================================= */
async function renderSettings() {
  const view = $("#view");
  const cfg = await api("/api/settings");
  state.settings = cfg;
  let usersList = [];
  if (isAdmin()) {
    try { usersList = (await api("/api/users")).users || []; } catch { usersList = []; }
  }

  view.innerHTML = `
    <div class="page-header">
      <div>
        <h1>${escapeHtml(t("settings_title"))}</h1>
        <p class="lede">${escapeHtml(t("settings_lede"))}</p>
      </div>
    </div>

    <div class="grid-2" style="margin-bottom:1.25rem">
      <div class="card">
        <h2 style="margin-bottom:.6rem">Account &amp; Role Access</h2>
        ${state.user ? `
          <div style="margin-bottom:.85rem">
            <div><strong>Signed in as:</strong> ${escapeHtml(state.user.display_name)} (<code>${escapeHtml(state.user.username)}</code>)</div>
            <div style="margin-top:.3rem"><strong>Role:</strong> <span class="badge badge-blue">${escapeHtml(state.user.role.toUpperCase())}</span></div>
          </div>` : `<p class="muted" style="margin-bottom:.85rem">Currently browsing as Guest. Sign in to unlock Reviewer or Admin capabilities.</p>`}
        <button class="btn btn-primary" id="s-auth-btn">${state.user ? "Manage / Switch Account" : "Sign In / Register"}</button>
      </div>

      <div class="card">
        <h2 style="margin-bottom:.6rem">Language &amp; Display</h2>
        <div class="field" style="margin-bottom:.85rem">
          <label class="toggle-wrap toggle-block" for="s-dark-mode">
            <input type="checkbox" id="s-dark-mode" class="toggle-input" role="switch" ${state.theme === "dark" ? "checked" : ""} />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>Dark Mode</span>
          </label>
        </div>
        <div class="field" style="margin-bottom:.75rem">
          <label for="s-lang">Interface Language</label>
          <select id="s-lang">
            <option value="en" ${state.lang === "en" ? "selected" : ""}>English</option>
            <option value="ur" ${state.lang === "ur" ? "selected" : ""}>اردو (Urdu)</option>
            <option value="roman_ur" ${state.lang === "roman_ur" ? "selected" : ""}>Roman Urdu</option>
          </select>
        </div>
        <button class="btn btn-outline" id="s-apply-lang">Apply Language</button>
      </div>
    </div>

    <div class="card" style="margin-bottom:1.25rem">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.75rem;flex-wrap:wrap;gap:.5rem">
        <h2>Privacy &amp; AI Matching Controls</h2>
        ${!isAdmin() ? `<span class="badge badge-warn">Administrator login required to save global policy</span>` : `<span class="badge badge-ok">Admin Edit Enabled</span>`}
      </div>

      <div class="form-grid">
        <div class="field">
          <label class="toggle-wrap toggle-block" for="s-mask">
            <input type="checkbox" id="s-mask" class="toggle-input" role="switch" ${cfg.mask_pii ? "checked" : ""} />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>Auto-mask phone, CNIC &amp; email in descriptions</span>
          </label>
        </div>
        <div class="field">
          <label class="toggle-wrap toggle-block" for="s-blur">
            <input type="checkbox" id="s-blur" class="toggle-input" role="switch" ${cfg.blur_photos_for_public ? "checked" : ""} />
            <span class="toggle-track"><span class="toggle-thumb"></span></span>
            <span>Blur uploaded photos for non-reviewers</span>
          </label>
        </div>
        <div class="field">
          <label for="s-policy">Contact Reveal Policy</label>
          <select id="s-policy">
            <option value="after_approval" ${cfg.contact_reveal_policy === "after_approval" ? "selected" : ""}>Reveal to Reviewer after Lead Approval</option>
            <option value="admin_only" ${cfg.contact_reveal_policy === "admin_only" ? "selected" : ""}>Administrator Only</option>
          </select>
        </div>
        <div class="field">
          <label for="s-w-text">Text Weight (${cfg.weights.text})</label>
          <input id="s-w-text" type="number" step="0.05" min="0" max="1" value="${cfg.weights.text}" />
        </div>
        <div class="field">
          <label for="s-w-ent">Entity/Visual Weight (${cfg.weights.entity})</label>
          <input id="s-w-ent" type="number" step="0.05" min="0" max="1" value="${cfg.weights.entity}" />
        </div>
        <div class="field">
          <label for="s-w-attr">Attribute Weight (${cfg.weights.attr})</label>
          <input id="s-w-attr" type="number" step="0.05" min="0" max="1" value="${cfg.weights.attr}" />
        </div>
        <div class="field">
          <label for="s-w-st">Location &amp; Time Weight (${cfg.weights.spatiotemporal})</label>
          <input id="s-w-st" type="number" step="0.05" min="0" max="1" value="${cfg.weights.spatiotemporal}" />
        </div>
        <div class="field">
          <label for="s-topk">Default Top-K Results</label>
          <input id="s-topk" type="number" min="3" max="15" value="${cfg.default_top_k}" />
        </div>
      </div>

      <div class="btn-row" style="margin-top:1rem">
        <button class="btn btn-primary" id="s-save-policy" ${isAdmin() ? "" : "disabled"}>Save Privacy &amp; AI Settings</button>
      </div>
    </div>

    ${isAdmin() && usersList.length ? `
      <div class="card">
        <h2 style="margin-bottom:.75rem">User Role Management (Administrator)</h2>
        <div class="table-wrapper">
          <table>
            <thead><tr><th>Username</th><th>Display Name</th><th>Role</th><th>Change Role</th></tr></thead>
            <tbody>
              ${usersList.map(u => `
                <tr>
                  <td class="mono">${escapeHtml(u.username)}</td>
                  <td>${escapeHtml(u.display_name)}</td>
                  <td><span class="badge badge-blue">${escapeHtml(u.role)}</span></td>
                  <td>
                    <select class="role-sel" data-uname="${escapeHtml(u.username)}" style="width:auto">
                      ${["public", "reviewer", "admin"].map(r => `<option value="${r}" ${r === u.role ? "selected" : ""}>${r}</option>`).join("")}
                    </select>
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>` : ""}
  `;

  $("#s-auth-btn").onclick = () => showAuthModal(() => renderSettings());
  $("#s-apply-lang").onclick = () => {
    applyLanguage($("#s-lang").value);
    toast("Language updated!", "ok");
    renderSettings();
  };
  const sDark = $("#s-dark-mode");
  if (sDark) {
    sDark.onchange = () => {
      applyTheme(sDark.checked ? "dark" : "light");
      toast(`${sDark.checked ? "Dark" : "Light"} mode enabled.`, "ok");
    };
  }

  $("#s-save-policy").onclick = async () => {
    try {
      const updated = await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          mask_pii: $("#s-mask").checked,
          blur_photos_for_public: $("#s-blur").checked,
          contact_reveal_policy: $("#s-policy").value,
          default_top_k: Number($("#s-topk").value),
          weights: {
            text: Number($("#s-w-text").value),
            entity: Number($("#s-w-ent").value),
            attr: Number($("#s-w-attr").value),
            spatiotemporal: Number($("#s-w-st").value),
          },
        }),
      });
      state.settings = updated;
      toast("Privacy and AI settings saved!", "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  };

  $$(".role-sel").forEach(sel => {
    sel.onchange = async () => {
      try {
        await api(`/api/users/${encodeURIComponent(sel.dataset.uname)}/role`, {
          method: "PATCH",
          body: JSON.stringify({ role: sel.value }),
        });
        toast(`Updated role for ${sel.dataset.uname} to ${sel.value}`, "ok");
        renderSettings();
      } catch (err) {
        toast(err.message, "err");
      }
    };
  });
}

/* =========================================================
   ROUTER & INIT
   ========================================================= */
async function route() {
  await ensureReady();
  applyNavPermissions();
  const hash = (location.hash || "#/").replace(/^#/, "") || "/";
  const path = hash.split("?")[0];

  $$(".rail-nav a").forEach(a => a.classList.toggle("active", a.dataset.route === path));
  closeMobileNav();

  const routes = {
    "/": renderDashboard,
    "/submit": renderSubmit,
    "/my-reports": renderMyReports,
    "/matches": renderMatchesPage,
    "/reports": renderReports,
    "/notifications": renderNotifications,
    "/review": renderReviewCases,
    "/model": renderModelLab,
    "/areas": renderAreaSearch,
    "/performance": renderPerformance,
    "/settings": renderSettings,
  };

  if (!routes[path]) {
    location.hash = "#/";
    return;
  }

  if (!canAccessRoute(path)) {
    const allowed = (ROUTE_ROLES[path] || ["admin"]).map(r => r.toUpperCase()).join(" / ");
    const view = $("#view");
    view.innerHTML = `
      <div class="card empty-state" style="max-width:560px;margin:2rem auto">
        <span class="badge badge-danger" style="margin-bottom:.65rem">Access Restricted</span>
        <h2 style="margin-bottom:.4rem">You do not have permission to view this page</h2>
        <p class="muted" style="margin-bottom:1.1rem">
          Current role: <strong>${escapeHtml(currentRole().toUpperCase())}</strong> · Required role: <strong>${escapeHtml(allowed)}</strong>.
          Please sign in with an authorized account to access this page.
        </p>
        <div class="btn-row" style="justify-content:center">
          <a href="#/" class="btn btn-primary btn-sm">Go to My Dashboard</a>
          <button type="button" class="btn btn-outline btn-sm" id="denied-auth-btn">${state.user ? "Switch Account" : "Sign In"}</button>
        </div>
      </div>`;
    const btn = $("#denied-auth-btn");
    if (btn) btn.onclick = () => showAuthModal();
    return;
  }

  await routes[path]();
}

window.addEventListener("hashchange", route);
applyTheme(state.theme);
applyLanguage(state.lang);
route();
