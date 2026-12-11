/* EduMate Frontend SPA Controller */
(function () {
  const state = {
    user: null,
    config: null,
    i18n: null,
    lang: "en",
    view: "dashboard",
    complaints: [],
    unreadCount: 0,
    chatHistory: [],
  };

  // ---------- Helpers ----------
  const $ = (sel) => document.querySelector(sel);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  function t(key, fallback) {
    return state.i18n?.[state.lang]?.[key] || state.i18n?.en?.[key] || fallback || key;
  }

  function toast(msg, type = "info") {
    const box = $("#toast-container");
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  }

  async function api(url, options = {}) {
    const isForm = options.body instanceof FormData;
    const headers = isForm ? {} : { "Content-Type": "application/json", ...(options.headers || {}) };
    const resp = await fetch(url, { credentials: "same-origin", ...options, headers });
    const ct = resp.headers.get("content-type") || "";
    const data = ct.includes("application/json") ? await resp.json() : await resp.text();
    if (!resp.ok) {
      throw new Error(data?.error || `Request failed (${resp.status})`);
    }
    return data;
  }

  function formatDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function badgeClass(val) {
    return "badge badge-" + String(val || "").toLowerCase().replace(/\s+/g, "-");
  }

  const LANG_LIST = [
    { code: "en", label: "English" },
    { code: "te", label: "తెలుగు (Telugu)" },
    { code: "hi", label: "हिन्दी (Hindi)" },
    { code: "ta", label: "தமிழ் (Tamil)" },
    { code: "kn", label: "ಕನ್ನಡ (Kannada)" },
    { code: "ml", label: "മലയാളം (Malayalam)" },
    { code: "mr", label: "मराठी (Marathi)" },
  ];

  const SPEECH_LOCALE_MAP = {
    en: "en-IN",
    te: "te-IN",
    hi: "hi-IN",
    ta: "ta-IN",
    kn: "kn-IN",
    ml: "ml-IN",
    mr: "mr-IN",
  };

  function langOptionsHtml(selectedCode, prefix = "") {
    return LANG_LIST.map(
      (l) => `<option value="${l.code}" ${selectedCode === l.code ? "selected" : ""}>${esc(prefix ? prefix + l.label : l.label)}</option>`
    ).join("");
  }

  function statusLabel(st) {
    const key = "status_" + String(st || "").toLowerCase().replace(/\s+/g, "_");
    return t(key, st);
  }

  function priorityLabel(pr) {
    const key = "priority_" + String(pr || "").toLowerCase();
    return t(key, pr);
  }

  function speakText(text, langCode) {
    if (!("speechSynthesis" in window)) {
      toast("Text-to-speech is not supported in this browser.", "error");
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = SPEECH_LOCALE_MAP[langCode] || "en-IN";
    window.speechSynthesis.speak(utter);
  }

  function captureDraftState() {
    const draft = {};
    const root = $("#main-content");
    if (!root) return draft;
    root.querySelectorAll("input[id], textarea[id], select[id]").forEach((el) => {
      if (el.type === "file") return;
      draft[el.id] = el.type === "checkbox" ? el.checked : el.value;
    });
    return draft;
  }

  function restoreDraftState(draft) {
    if (!draft) return;
    Object.entries(draft).forEach(([id, val]) => {
      if (id === "cmp-lang" || id === "prof-lang") return;
      const el = document.getElementById(id);
      if (!el) return;
      if (el.type === "checkbox") el.checked = Boolean(val);
      else el.value = val;
    });
  }

  function applyStaticI18n() {
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (key) el.textContent = t(key, el.textContent);
    });
    const searchEl = $("#global-search");
    if (searchEl) searchEl.placeholder = t("search_placeholder", "Search tickets or KB...");
  }

  // ---------- Icons ----------
  function svgIcon(name) {
    const icons = {
      dashboard: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/></svg>`,
      list: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></svg>`,
      plus: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 8v8M8 12h8"/></svg>`,
      mic: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/></svg>`,
      bot: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4"/><line x1="8" y1="16" x2="8" y2="16"/><line x1="16" y1="16" x2="16" y2="16"/></svg>`,
      book: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>`,
      map: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/></svg>`,
      bell: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>`,
      star: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>`,
      user: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`,
      cpu: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/></svg>`,
      alert: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`,
      chart: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/></svg>`,
      building: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="2" width="16" height="20" rx="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01M16 6h.01M12 6h.01M12 10h.01M12 14h.01M16 10h.01M16 14h.01M8 10h.01M8 14h.01"/></svg>`,
      settings: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>`,
      logout: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>`,
    };
    return icons[name] || icons.dashboard;
  }

  // ---------- Sidebar Navigation by Role ----------
  function getMenuItems() {
    const role = state.user?.role || "student";
    if (role === "student") {
      return [
        { id: "dashboard", label: t("dashboard", "Dashboard"), icon: "dashboard" },
        { id: "requests", label: t("my_requests", "My Requests"), icon: "list" },
        { id: "submit", label: t("submit_complaint", "Submit Complaint"), icon: "plus" },
        { id: "assistant", label: t("ask_ai", "Ask AI"), icon: "bot" },
        { id: "kb", label: t("knowledge_base", "Knowledge Base"), icon: "book" },
        { id: "campus_nav", label: t("campus_navigation", "Campus Navigation"), icon: "map" },
        { id: "triage", label: t("ai_triage", "AI Triage"), icon: "cpu" },
        { id: "notifications", label: t("notifications", "Notifications"), icon: "bell", badge: state.unreadCount },
        { id: "feedback", label: t("feedback", "Feedback"), icon: "star" },
        { id: "profile", label: t("profile", "Profile"), icon: "user" },
      ];
    }
    if (role === "staff") {
      return [
        { id: "dashboard", label: t("dashboard", "Dashboard"), icon: "dashboard" },
        { id: "my_tickets", label: t("my_tickets", "My Tickets"), icon: "user" },
        { id: "assigned", label: t("assigned_complaints", "Assigned Complaints"), icon: "list" },
        { id: "priority", label: t("priority_management", "Priority Management"), icon: "alert" },
        { id: "escalations", label: t("escalations", "Escalations"), icon: "alert" },
        { id: "triage", label: t("ai_triage", "AI Triage"), icon: "cpu" },
        { id: "campus_nav", label: t("campus_navigation", "Campus Navigation"), icon: "map" },
        { id: "notifications", label: t("notifications", "Notifications"), icon: "bell", badge: state.unreadCount },
        { id: "reports", label: t("reports", "Reports"), icon: "chart" },
        { id: "settings", label: t("settings", "Settings"), icon: "settings" },
      ];
    }
    return [
      { id: "dashboard", label: t("dashboard", "Dashboard"), icon: "dashboard" },
      { id: "users", label: t("users", "Users"), icon: "user" },
      { id: "departments", label: t("departments", "Departments"), icon: "building" },
      { id: "campus_nav", label: t("campus_navigation", "Campus Navigation"), icon: "map" },
      { id: "analytics", label: t("analytics", "Analytics"), icon: "chart" },
      { id: "triage", label: t("ai_triage", "AI Triage"), icon: "cpu" },
      { id: "escalations", label: t("escalations", "Escalations"), icon: "alert" },
      { id: "feedback", label: t("feedback", "Feedback"), icon: "star" },
      { id: "reports", label: t("reports", "Reports"), icon: "list" },
      { id: "settings", label: t("settings", "Settings"), icon: "settings" },
    ];
  }

  function renderSidebar() {
    const nav = $("#sidebar-nav");
    const items = getMenuItems();
    const roleLabel =
      state.user.role === "admin"
        ? "Admin Portal"
        : state.user.role === "staff"
        ? "Department Staff"
        : "Student Portal";
    $("#sidebar-role-label").textContent = roleLabel;

    nav.innerHTML =
      items
        .map(
          (it) => `
      <button type="button" class="nav-item ${state.view === it.id ? "active" : ""}" data-nav="${it.id}">
        <span class="nav-item-left">${svgIcon(it.icon)}<span>${esc(it.label)}</span></span>
        ${it.badge ? `<span class="nav-badge">${it.badge}</span>` : ""}
      </button>`
        )
        .join("") +
      `<button type="button" class="nav-item" id="sidebar-logout-btn" style="margin-top:auto;color:#fca5a5;">
        <span class="nav-item-left">${svgIcon("logout")}<span>${esc(t("logout", "Logout"))}</span></span>
      </button>`;

    nav.querySelectorAll("[data-nav]").forEach((btn) => {
      btn.addEventListener("click", () => {
        navigate(btn.getAttribute("data-nav"));
        $("#sidebar").classList.remove("open");
      });
    });
    $("#sidebar-logout-btn").addEventListener("click", logout);
  }

  function updateNotifBadge(count) {
    state.unreadCount = count;
    const dot = $("#topbar-notif-badge");
    if (count > 0) {
      dot.textContent = count > 99 ? "99+" : String(count);
      dot.classList.remove("hidden");
    } else {
      dot.classList.add("hidden");
    }
    renderSidebar();
  }

  async function refreshNotificationsBadge() {
    try {
      const data = await api("/api/notifications");
      updateNotifBadge(data.unread_count || 0);
    } catch (_) {}
  }

  function navigate(viewId, searchQuery = "") {
    state.view = viewId;
    renderSidebar();
    const item = getMenuItems().find((i) => i.id === viewId);
    $("#topbar-title").textContent = item ? item.label : "EduMate";
    renderCurrentView(searchQuery);
  }

  // ---------- Authentication ----------
  function showAuthAlert(msg, type = "danger") {
    const el = $("#auth-alert");
    el.className = `alert alert-${type}`;
    el.textContent = msg;
    el.classList.remove("hidden");
  }

  function hideAuthAlert() {
    $("#auth-alert").classList.add("hidden");
  }

  function showSignInForm() {
    hideAuthAlert();
    $("#signin-form").classList.remove("hidden");
    $("#forgot-form").classList.add("hidden");
  }

  function setupAuthEvents() {
    $("#forgot-pw-link").addEventListener("click", (e) => {
      e.preventDefault();
      hideAuthAlert();
      $("#signin-form").classList.add("hidden");
      $("#forgot-form").classList.remove("hidden");
    });

    $("#back-to-signin").addEventListener("click", (e) => {
      e.preventDefault();
      showSignInForm();
    });

    document.querySelectorAll("[data-toggle-pw]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = document.getElementById(btn.getAttribute("data-toggle-pw"));
        if (target.type === "password") {
          target.type = "text";
          btn.textContent = "Hide";
        } else {
          target.type = "password";
          btn.textContent = "Show";
        }
      });
    });

    document.querySelectorAll("[data-demo-email]").forEach((chip) => {
      chip.addEventListener("click", () => {
        $("#login-email").value = chip.getAttribute("data-demo-email");
        $("#login-password").value = chip.getAttribute("data-demo-pw");
      });
    });

    $("#google-signin-btn").addEventListener("click", async () => {
      try {
        const res = await api("/api/auth/google/login");
        if (res.auth_url) window.location.href = res.auth_url;
      } catch (err) {
        showAuthAlert(err.message, "info");
      }
    });

    $("#signin-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      hideAuthAlert();
      try {
        const res = await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({
            email: $("#login-email").value.trim(),
            password: $("#login-password").value,
            remember_me: $("#login-remember").checked,
          }),
        });
        enterApp(res.user, res.unread_notifications || 0);
        toast(`Welcome back, ${res.user.full_name}!`, "success");
      } catch (err) {
        showAuthAlert(err.message, "danger");
      }
    });

    $("#forgot-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api("/api/auth/forgot-password", {
          method: "POST",
          body: JSON.stringify({ email: $("#forgot-email").value.trim() }),
        });
        $("#reset-step-2").classList.remove("hidden");
        if (res.dev_reset_token) {
          $("#reset-token-input").value = res.dev_reset_token;
        }
        showAuthAlert(res.message, "info");
      } catch (err) {
        showAuthAlert(err.message, "danger");
      }
    });

    $("#confirm-reset-btn").addEventListener("click", async () => {
      try {
        const res = await api("/api/auth/reset-password", {
          method: "POST",
          body: JSON.stringify({
            token: $("#reset-token-input").value.trim(),
            new_password: $("#reset-new-pw").value,
          }),
        });
        showSignInForm();
        showAuthAlert(res.message, "success");
      } catch (err) {
        showAuthAlert(err.message, "danger");
      }
    });
  }

  function enterApp(user, unread = 0) {
    state.user = user;
    state.lang = user.preferred_language || state.lang || "en";
    $("#app-lang-select").value = state.lang;
    $("#auth-lang-select").value = state.lang;
    $("#auth-view").classList.add("hidden");
    $("#app-view").classList.remove("hidden");
    $("#user-name-top").textContent = user.full_name;
    $("#user-role-top").textContent = user.role;
    $("#user-avatar").textContent = user.full_name.charAt(0).toUpperCase();
    applyStaticI18n();
    updateNotifBadge(unread);
    navigate("dashboard");
  }

  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    state.user = null;
    state.chatHistory = [];
    $("#app-view").classList.add("hidden");
    $("#auth-view").classList.remove("hidden");
    toast("Signed out successfully.");
  }

  // ---------- Ticket Detail Modal ----------
  async function openTicketModal(ticketId) {
    try {
      const data = await api(`/api/complaints/${encodeURIComponent(ticketId)}`);
      const c = data.complaint;
      const isStaffOrAdmin = state.user.role === "staff" || state.user.role === "admin";
      const modal = $("#modal-card");

      modal.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:14px;">
          <div>
            <span class="badge badge-assigned" style="margin-bottom:6px;">${esc(c.ticket_id)}</span>
            <h3 style="font-size:1.2rem;color:var(--navy-900);">${esc(c.title)}</h3>
            <div style="font-size:0.83rem;color:var(--text-muted);margin-top:3px;">
              Submitted by <strong>${esc(c.student_name)}</strong> via <strong>${esc(c.submission_channel.toUpperCase())}</strong> • ${formatDate(c.created_at)}
            </div>
          </div>
          <button class="btn btn-outline btn-sm" id="close-modal-btn">✕ ${esc(t("close_btn", "Close"))}</button>
        </div>

        <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px;">
          <span class="${badgeClass(c.status)}">${esc(statusLabel(c.status))}</span>
          <span class="${badgeClass(c.priority)}">${esc(priorityLabel(c.priority))}</span>
          <span class="badge badge-low">${esc(c.category)}</span>
          <span class="badge badge-submitted">${esc(c.department_name)} (${esc(c.assignment_group)})</span>
          <span class="badge ${c.sentiment === "Distressed" || c.sentiment === "Frustrated" ? "badge-high" : "badge-low"}">Sentiment: ${esc(c.sentiment)}</span>
          ${c.is_flagged_human_review ? `<span class="badge badge-high">Flagged for Human Review</span>` : ""}
          ${c.potential_duplicate_of ? `<span class="badge badge-medium">Possible Duplicate: ${esc(c.potential_duplicate_of)} (${Math.round((c.similarity_score || 0) * 100)}%)</span>` : ""}
        </div>

        ${c.potential_duplicate_of ? `
          <div style="padding:12px 14px;border:1px solid #fcd34d;background:#fffbeb;border-radius:10px;margin-bottom:14px;font-size:0.85rem;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
              <strong style="color:#92400e;">Suspected Duplicate Reference: ${esc(c.potential_duplicate_of)} (${Math.round((c.similarity_score || 0) * 100)}% similarity)</strong>
              ${c.duplicate_reference ? `<button type="button" class="btn btn-outline btn-sm" id="dup-open-ref-btn" data-dup-ticket="${esc(c.duplicate_reference.ticket_id)}">View Existing Complaint</button>` : ""}
            </div>
            ${c.duplicate_reference ? `
              <div style="color:#78350f;margin-bottom:6px;">
                <strong>${esc(c.duplicate_reference.title)}</strong> • ${esc(c.duplicate_reference.category)} • ${esc(c.duplicate_reference.department)} • Status: <strong>${esc(c.duplicate_reference.status)}</strong>
                <div style="margin-top:3px;color:#451a03;">${esc(c.duplicate_reference.description)}</div>
              </div>` : ""}
            ${isStaffOrAdmin ? `
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:8px;">
                <span style="font-size:0.78rem;color:#78350f;">Status: <strong>${c.ai_classification?.verified_accurate === true ? "Confirmed Related Reference" : "Pending Staff/Admin Review"}</strong></span>
                <button type="button" class="btn btn-secondary btn-sm" id="dup-confirm-btn">Confirm Duplicate Reference</button>
                <button type="button" class="btn btn-outline btn-sm" id="dup-dismiss-btn">Dismiss as Separate Issue</button>
              </div>
              <div style="font-size:0.75rem;color:#92400e;margin-top:4px;">Reviewing preserves both original complaint records and status histories (no automatic merge).</div>
            ` : `<div style="font-size:0.76rem;color:#92400e;">Your complaint remains independent and will still be processed normally.</div>`}
          </div>` : ""}

        <div class="card" style="background:var(--sky-50);border-color:var(--border-blue);padding:14px;margin-bottom:14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:8px;">
            <strong style="font-size:0.86rem;">Complaint Description (Original: ${esc(c.original_language.toUpperCase())})</strong>
            <div style="display:flex;gap:6px;align-items:center;">
              <select id="modal-translate-lang" class="lang-select" style="padding:4px 8px;font-size:0.8rem;">
                ${langOptionsHtml(state.lang, "")}
              </select>
              <button type="button" class="btn btn-secondary btn-sm" id="modal-translate-btn">${esc(t("translate_btn", "Translate"))}</button>
            </div>
          </div>
          <p id="modal-orig-desc" style="white-space:pre-wrap;font-size:0.92rem;">${esc(c.description)}</p>
          ${c.original_language !== "en" && c.translated_description_en ? `<div style="margin-top:8px;padding-top:8px;border-top:1px dashed var(--border-blue);font-size:0.86rem;"><strong>English Meaning:</strong> ${esc(c.translated_description_en)}</div>` : ""}
          <div id="modal-translated-output" class="hidden" style="margin-top:8px;padding:8px 10px;background:#fff;border-radius:8px;font-size:0.86rem;"></div>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:14px;font-size:0.85rem;">
          <div style="padding:10px 12px;background:#f8fafc;border-radius:10px;border:1px solid var(--border);">
            <div style="color:var(--text-muted);">Expected Resolution ETA</div>
            <strong>${formatDate(c.expected_resolution_at)}</strong>
          </div>
          <div style="padding:10px 12px;background:#f8fafc;border-radius:10px;border:1px solid var(--border);">
            <div style="color:var(--text-muted);">SLA Deadline ${c.is_overdue ? `<span style="color:var(--danger);font-weight:700;">(${c.hours_overdue}h overdue)</span>` : ""}</div>
            <strong>${formatDate(c.sla_deadline_at)}</strong>
          </div>
        </div>

        ${c.attachments?.length ? `
          <div style="margin-bottom:14px;">
            <strong style="font-size:0.86rem;">Attachments (${c.attachments.length}):</strong>
            <div class="attachment-list">
              ${c.attachments.map((a) => `
                <div class="attachment-chip" style="flex-direction:column;align-items:stretch;gap:8px;">
                  <div style="display:flex;align-items:center;gap:10px;">
                    ${a.is_image
                      ? `<img src="${a.view_url}" alt="${esc(a.original_filename)}" class="attachment-thumb" />`
                      : `<div class="attachment-ext-badge">${esc((a.original_filename.split(".").pop() || "FILE").toUpperCase().slice(0, 4))}</div>`}
                    <div style="min-width:0;flex:1;">
                      <div style="font-weight:600;color:var(--navy-900);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${esc(a.original_filename)}">${esc(a.original_filename)}</div>
                      <div style="font-size:0.75rem;color:var(--text-muted);">${Math.max(1, Math.round(a.file_size / 1024))} KB</div>
                    </div>
                  </div>
                  <div style="display:flex;gap:6px;">
                    <a class="btn btn-secondary btn-sm" style="flex:1;" href="${a.view_url}" target="_blank" rel="noopener">View</a>
                    <a class="btn btn-outline btn-sm" style="flex:1;" href="${a.download_url}" download="${esc(a.original_filename)}">Download</a>
                  </div>
                </div>`).join("")}
            </div>
          </div>` : ""}

        ${c.ai_classification ? `
          <div style="padding:12px;border:1px solid var(--border-blue);border-radius:10px;margin-bottom:14px;font-size:0.84rem;">
            <strong>AI Triage Audit (${esc(c.ai_classification.model_used)})</strong> •
            Confidence: <strong>${Math.round(c.ai_classification.confidence_score * 100)}%</strong> •
            Urgency: <strong>${esc(c.ai_classification.urgency_level)} (${c.ai_classification.urgency_score})</strong> •
            Latency: <strong>${c.ai_classification.classification_time_ms} ms</strong>
            <div style="color:var(--text-muted);margin-top:4px;">${esc(c.ai_classification.explanation || "")}</div>
          </div>` : ""}

        ${isStaffOrAdmin ? `
          <div style="padding:14px;background:#f8fafc;border-radius:12px;border:1px solid var(--border);margin-bottom:14px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;flex-wrap:wrap;gap:8px;">
              <strong>Department Staff / Admin Resolution Controls</strong>
              <div style="display:flex;gap:8px;">
                ${!c.accepted_by_staff ? `<button class="btn btn-secondary btn-sm" id="accept-ticket-btn">Accept Assignment</button>` : `<span class="badge badge-resolved">Accepted</span>`}
                <button class="btn btn-danger btn-sm" id="escalate-ticket-btn">Escalate</button>
              </div>
            </div>
            <div class="form-row">
              <div class="form-group">
                <label class="form-label">Update Status</label>
                <select id="modal-status-select" class="form-control">
                  ${["Submitted", "Assigned", "In Progress", "Escalated", "Resolved", "Closed"].map((st) => `<option value="${st}" ${c.status === st ? "selected" : ""}>${st}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">Priority</label>
                <select id="modal-prio-select" class="form-control">
                  ${["High", "Medium", "Low"].map((p) => `<option value="${p}" ${c.priority === p ? "selected" : ""}>${p}</option>`).join("")}
                </select>
              </div>
            </div>
            <div class="form-group">
              <label class="form-label">Resolution Note / Student Communication</label>
              <textarea id="modal-note-input" class="form-control" rows="2" placeholder="Add resolution update or instructions for the student..."></textarea>
            </div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <button class="btn btn-primary btn-sm" id="save-status-btn">Save Update</button>
              <button class="btn btn-outline btn-sm" id="sn-preview-btn">ServiceNow Incident Payload</button>
            </div>
            <pre id="sn-payload-pre" class="hidden" style="margin-top:10px;padding:10px;background:#0b1736;color:#dbeafe;border-radius:8px;font-size:0.78rem;overflow-x:auto;"></pre>
          </div>` : ""}

        <div>
          <strong style="font-size:0.9rem;">Workflow Status History &amp; Tracking Timeline</strong>
          <div style="margin-top:8px;display:flex;flex-direction:column;gap:8px;">
            ${(c.status_history || []).map((h) => `
              <div style="padding:9px 12px;border-left:3px solid var(--royal-600);background:#f8fbff;border-radius:0 8px 8px 0;font-size:0.84rem;">
                <div><strong>${esc(statusLabel(h.new_status))}</strong> <span style="color:var(--text-muted);">by ${esc(h.changed_by)} • ${formatDate(h.created_at)}</span></div>
                ${h.note ? `<div style="margin-top:2px;color:#334155;">${esc(h.note)}</div>` : ""}
                ${h.note && h.note.startsWith("Attached ") && c.attachments?.length ? `
                  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;">
                    ${c.attachments.map((a) => `<a class="btn btn-outline btn-sm" style="padding:3px 8px;font-size:0.75rem;" href="${a.view_url}" target="_blank" rel="noopener">📎 ${esc(a.original_filename)}</a>`).join("")}
                  </div>` : ""}
              </div>`).join("")}
          </div>
        </div>
      `;

      $("#modal-backdrop").classList.remove("hidden");
      $("#close-modal-btn").addEventListener("click", () => $("#modal-backdrop").classList.add("hidden"));
      const dupOpenBtn = $("#dup-open-ref-btn");
      if (dupOpenBtn) {
        dupOpenBtn.addEventListener("click", () => openTicketModal(dupOpenBtn.getAttribute("data-dup-ticket")));
      }

      $("#modal-translate-btn").addEventListener("click", async () => {
        const tgt = $("#modal-translate-lang").value;
        const tr = await api(`/api/complaints/${encodeURIComponent(c.ticket_id)}/translate`, {
          method: "POST",
          body: JSON.stringify({ target_lang: tgt }),
        });
        const out = $("#modal-translated-output");
        const noticeHtml = tr.notice ? `<div style="margin-top:4px;font-size:0.78rem;color:#92400e;">${esc(tr.notice)}</div>` : "";
        out.innerHTML = `<strong>${esc(t("translate_btn", "Translated"))} (${tgt.toUpperCase()} • ${esc(tr.provider)}):</strong><div>${esc(tr.translated_title)} — ${esc(tr.translated_description)}</div>${noticeHtml}`;
        out.classList.remove("hidden");
      });

      if (isStaffOrAdmin) {
        const dupConfirmBtn = $("#dup-confirm-btn");
        if (dupConfirmBtn) {
          dupConfirmBtn.addEventListener("click", async () => {
            const res = await api(`/api/complaints/${encodeURIComponent(c.ticket_id)}/review-duplicate`, {
              method: "POST",
              body: JSON.stringify({ decision: "confirm", note: $("#modal-note-input")?.value || "" }),
            });
            toast(res.message, "success");
            openTicketModal(c.ticket_id);
            renderCurrentView();
          });
        }
        const dupDismissBtn = $("#dup-dismiss-btn");
        if (dupDismissBtn) {
          dupDismissBtn.addEventListener("click", async () => {
            const res = await api(`/api/complaints/${encodeURIComponent(c.ticket_id)}/review-duplicate`, {
              method: "POST",
              body: JSON.stringify({ decision: "dismiss", note: $("#modal-note-input")?.value || "" }),
            });
            toast(res.message, "success");
            openTicketModal(c.ticket_id);
            renderCurrentView();
          });
        }
        const acceptBtn = $("#accept-ticket-btn");
        if (acceptBtn) {
          acceptBtn.addEventListener("click", async () => {
            await api(`/api/complaints/${encodeURIComponent(c.ticket_id)}/accept`, { method: "POST" });
            toast("Ticket accepted.", "success");
            openTicketModal(c.ticket_id);
            renderCurrentView();
          });
        }
        $("#save-status-btn").addEventListener("click", async () => {
          await api(`/api/complaints/${encodeURIComponent(c.ticket_id)}/status`, {
            method: "POST",
            body: JSON.stringify({
              status: $("#modal-status-select").value,
              priority: $("#modal-prio-select").value,
              note: $("#modal-note-input").value,
            }),
          });
          toast("Ticket status updated and student notified.", "success");
          openTicketModal(c.ticket_id);
          renderCurrentView();
        });
        $("#escalate-ticket-btn").addEventListener("click", async () => {
          await api(`/api/escalations/${encodeURIComponent(c.ticket_id)}`, {
            method: "POST",
            body: JSON.stringify({ reason: $("#modal-note-input").value || "Escalated for immediate management review." }),
          });
          toast("Ticket escalated.", "success");
          openTicketModal(c.ticket_id);
          renderCurrentView();
        });
        $("#sn-preview-btn").addEventListener("click", async () => {
          const sn = await api(`/api/servicenow/preview/${encodeURIComponent(c.ticket_id)}`);
          const pre = $("#sn-payload-pre");
          pre.textContent = JSON.stringify(sn, null, 2);
          pre.classList.remove("hidden");
        });
      }
    } catch (err) {
      toast(err.message, "error");
    }
  }

  function renderComplaintTable(list, emptyMsg = "No complaints found.") {
    if (!list.length) {
      return `<div style="padding:28px;text-align:center;color:var(--text-muted);">${esc(emptyMsg)}</div>`;
    }
    return `
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>${esc(t("ticket_id", "Ticket ID"))}</th>
              <th>${esc(t("title_col", "Title"))}</th>
              <th>${esc(t("category", "Category"))}</th>
              <th>${esc(t("department", "Department"))}</th>
              <th>${esc(t("priority", "Priority"))}</th>
              <th>${esc(t("status", "Status"))}</th>
              <th>${esc(t("date_submitted", "Date Submitted"))}</th>
              <th>${esc(t("action_col", "Action"))}</th>
            </tr>
          </thead>
          <tbody>
            ${list.map((c) => `
              <tr>
                <td><strong>${esc(c.ticket_id)}</strong>${c.is_anonymous ? ` <span class="badge badge-submitted">Anon</span>` : ""}${c.potential_duplicate_of && ["staff", "admin"].includes(state.user?.role) ? ` <span class="badge badge-medium">Possible Dup</span>` : ""}</td>
                <td>
                  <div style="font-weight:600;color:var(--navy-900);">${esc(c.title)}</div>
                  ${c.is_overdue ? `<span style="font-size:0.75rem;color:var(--danger);font-weight:600;">Overdue by ${c.hours_overdue}h</span>` : ""}
                </td>
                <td>${esc(c.category)}</td>
                <td>${esc(c.department_name)}</td>
                <td><span class="${badgeClass(c.priority)}">${esc(priorityLabel(c.priority))}</span></td>
                <td><span class="${badgeClass(c.status)}">${esc(statusLabel(c.status))}</span></td>
                <td>${formatDate(c.created_at)}</td>
                <td><button type="button" class="btn btn-secondary btn-sm" data-open-ticket="${esc(c.ticket_id)}">${esc(t("view_btn", "View"))}</button></td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>`;
  }

  function bindTicketOpenButtons(root) {
    root.querySelectorAll("[data-open-ticket]").forEach((btn) => {
      btn.addEventListener("click", () => openTicketModal(btn.getAttribute("data-open-ticket")));
    });
  }

  // ---------- View Renderers ----------
  async function renderCurrentView(searchQuery = "") {
    const root = $("#main-content");
    root.innerHTML = `<div class="card" style="text-align:center;padding:36px;color:var(--text-muted);">Loading...</div>`;

    try {
      const role = state.user.role;

      if (state.view === "dashboard") {
        if (role === "student") return await renderStudentDashboard(root);
        if (role === "staff") return await renderStaffDashboard(root);
        return await renderAdminDashboard(root);
      }

      if (state.view === "requests" || state.view === "my_tickets" || state.view === "assigned" || state.view === "priority") {
        return await renderComplaintListView(root, searchQuery);
      }
      if (state.view === "submit") return renderSubmitComplaintView(root);
      if (state.view === "assistant") return renderAssistantView(root);
      if (state.view === "kb") return await renderKnowledgeBaseView(root, searchQuery);
      if (state.view === "campus_nav") return await renderCampusNavView(root);
      if (state.view === "triage") return await renderAITriageView(root);
      if (state.view === "escalations") return await renderEscalationsView(root);
      if (state.view === "notifications") return await renderNotificationsView(root);
      if (state.view === "feedback") return await renderFeedbackView(root);
      if (state.view === "profile") return renderProfileView(root);
      if (state.view === "users") return await renderAdminUsersView(root);
      if (state.view === "departments") return await renderAdminDepartmentsView(root);
      if (state.view === "analytics") return await renderAdminDashboard(root, true);
      if (state.view === "reports") return await renderReportsView(root);
      if (state.view === "settings") return await renderSettingsView(root);
    } catch (err) {
      root.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  }

  // 1. Student Dashboard
  async function renderStudentDashboard(root) {
    const data = await api("/api/complaints");
    const list = data.complaints || [];
    const total = list.length;
    const resolved = list.filter((c) => c.status === "Resolved" || c.status === "Closed").length;
    const pending = total - resolved;

    root.innerHTML = `
      <div class="welcome-banner">
        <div>
          <h2>Welcome back, ${esc(state.user.full_name)}!</h2>
          <p>${esc(t("slogan", "Your Campus. Your Support. One Smart Platform."))}</p>
        </div>
        <button class="btn btn-outline" id="dash-track-btn" style="background:#fff;color:var(--royal-700);">${esc(t("track_requests", "Track Your Requests"))}</button>
      </div>

      <div class="stats-grid" style="grid-template-columns:repeat(3, minmax(0,1fr));">
        <div class="stat-card">
          <div>
            <div class="stat-label">${esc(t("total_complaints", "Total Complaints"))}</div>
            <div class="stat-value">${total}</div>
          </div>
          <div class="stat-icon">${svgIcon("list")}</div>
        </div>
        <div class="stat-card">
          <div>
            <div class="stat-label">${esc(t("pending_complaints", "Pending Complaints"))}</div>
            <div class="stat-value" style="color:var(--warning);">${pending}</div>
          </div>
          <div class="stat-icon" style="background:var(--warning-bg);color:var(--warning);">${svgIcon("alert")}</div>
        </div>
        <div class="stat-card">
          <div>
            <div class="stat-label">${esc(t("resolved_complaints", "Resolved Complaints"))}</div>
            <div class="stat-value" style="color:var(--success);">${resolved}</div>
          </div>
          <div class="stat-icon" style="background:var(--success-bg);color:var(--success);">${svgIcon("star")}</div>
        </div>
      </div>

      <h3 style="font-size:1rem;color:var(--navy-900);margin-bottom:12px;">${esc(t("quick_actions", "Quick Actions"))}</h3>
      <div class="quick-actions-grid">
        <button class="action-card" data-qa="submit">
          <div class="stat-icon">${svgIcon("plus")}</div>
          <h4>${esc(t("submit_a_complaint", "Submit a Complaint"))}</h4>
          <p>AI auto-categorizes and routes your issue instantly.</p>
        </button>
        <button class="action-card" data-qa="requests">
          <div class="stat-icon">${svgIcon("list")}</div>
          <h4>${esc(t("track_your_request", "Track Your Request"))}</h4>
          <p>Monitor status updates, SLA deadlines, and staff notes.</p>
        </button>
        <button class="action-card" data-qa="assistant">
          <div class="stat-icon">${svgIcon("bot")}</div>
          <h4>${esc(t("ask_ai_assistant", "Ask AI Assistant"))}</h4>
          <p>Get instant campus help in English, Telugu, or Hindi.</p>
        </button>
        <button class="action-card" data-qa="kb">
          <div class="stat-icon">${svgIcon("book")}</div>
          <h4>${esc(t("browse_knowledge_base", "Browse Knowledge Base"))}</h4>
          <p>Search verified FAQs before raising a support ticket.</p>
        </button>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${esc(t("recent_complaints", "Recent Complaints"))}</h3>
          <button class="btn btn-secondary btn-sm" id="dash-view-all-btn">View All</button>
        </div>
        ${renderComplaintTable(list.slice(0, 6), "You haven't submitted any complaints yet.")}
      </div>
    `;

    $("#dash-track-btn").addEventListener("click", () => navigate("requests"));
    $("#dash-view-all-btn").addEventListener("click", () => navigate("requests"));
    root.querySelectorAll("[data-qa]").forEach((btn) => {
      btn.addEventListener("click", () => navigate(btn.getAttribute("data-qa")));
    });
    bindTicketOpenButtons(root);
  }

  // 2. Complaint List / Staff Queue / Priority Management
  async function renderComplaintListView(root, initialSearch = "") {
    const categories = state.config?.categories || [];
    root.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${esc($("#topbar-title").textContent)}</h3>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <input id="filter-search" class="form-control" style="width:190px;" placeholder="Ticket ID or title..." value="${esc(initialSearch)}" />
            <select id="filter-cat" class="lang-select">
              <option value="All">All Categories</option>
              ${categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}
            </select>
            <select id="filter-prio" class="lang-select">
              <option value="All">All Priorities</option>
              <option value="High" ${state.view === "priority" ? "selected" : ""}>High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
            <select id="filter-status" class="lang-select">
              <option value="All">All Statuses</option>
              ${["Submitted", "Assigned", "In Progress", "Escalated", "Resolved", "Closed"].map((s) => `<option value="${s}">${s}</option>`).join("")}
            </select>
            ${state.user.role !== "student" ? `<label style="display:flex;align-items:center;gap:6px;font-size:0.84rem;"><input type="checkbox" id="filter-overdue" /> Overdue Only</label>` : ""}
          </div>
        </div>
        <div id="complaint-list-table"></div>
      </div>`;

    async function loadFiltered() {
      const qs = new URLSearchParams({
        search: $("#filter-search").value.trim(),
        category: $("#filter-cat").value,
        priority: $("#filter-prio").value,
        status: $("#filter-status").value,
        overdue_only: $("#filter-overdue")?.checked ? "true" : "false",
      });
      const res = await api(`/api/complaints?${qs.toString()}`);
      let items = res.complaints || [];
      if (state.view === "my_tickets") {
        items = items.filter((c) => c.assigned_staff_id === state.user.id);
      }
      const tbl = $("#complaint-list-table");
      tbl.innerHTML = renderComplaintTable(items);
      bindTicketOpenButtons(tbl);
    }

    ["#filter-search", "#filter-cat", "#filter-prio", "#filter-status", "#filter-overdue"].forEach((s) => {
      const el = $(s);
      if (el) el.addEventListener(s === "#filter-search" ? "input" : "change", loadFiltered);
    });
    await loadFiltered();
  }

  // 3. Submit Complaint View (Typed + Optional Supporting Attachments)
  function renderSubmitComplaintView(root) {
    const categories = state.config?.categories || [];
    const depts = state.config?.departments || [];
    let isSubmitting = false;

    root.innerHTML = `
      <div style="display:grid;grid-template-columns:1.35fr 0.85fr;gap:22px;align-items:start;">
        <div class="card">
          <div class="card-header">
            <h3 class="card-title">${esc(t("submit_complaint", "Submit Complaint"))}</h3>
            <span class="badge badge-low">AI Smart Triage Enabled</span>
          </div>
          <form id="submit-complaint-form">
            <div class="form-group">
              <label class="form-label">${esc(t("complaint_title", "Complaint Title"))}</label>
              <input id="cmp-title" class="form-control" placeholder="e.g., Examination fee paid but not showing" required />
            </div>
            <div class="form-group">
              <label class="form-label">${esc(t("detailed_description", "Detailed Description"))}</label>
              <textarea id="cmp-desc" class="form-control" rows="5" placeholder="Describe your complaint in English, Telugu, Hindi, Tamil, Kannada, Malayalam, or Marathi..." required></textarea>
            </div>
            <div class="form-row">
              <div class="form-group">
                <label class="form-label">${esc(t("category", "Category"))}</label>
                <select id="cmp-category" class="form-control">
                  <option value="Auto">Auto-Detect via AI Smart Triage (Recommended)</option>
                  ${categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${esc(t("priority", "Priority"))}</label>
                <select id="cmp-priority" class="form-control">
                  <option value="Auto">Auto-Detect Urgency via AI</option>
                  <option value="High">High</option>
                  <option value="Medium">Medium</option>
                  <option value="Low">Low</option>
                </select>
              </div>
            </div>
            <div class="form-row">
              <div class="form-group">
                <label class="form-label">${esc(t("department", "Department"))}</label>
                <select id="cmp-dept" class="form-control">
                  <option value="">Auto-Route via AI Triage</option>
                  ${depts.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join("")}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">${esc(t("preferred_language", "Preferred Language"))}</label>
                <select id="cmp-lang" class="form-control">
                  ${langOptionsHtml(state.lang)}
                </select>
              </div>
            </div>
            <div class="form-group">
              <label class="form-label">${esc(t("attachment", "Supporting Attachments"))} <span style="color:var(--text-muted);font-weight:400;">(Optional — PDF, JPG, JPEG, PNG, DOCX, TXT • Max 5 files, 5 MB each)</span></label>
              <input id="cmp-file" type="file" class="form-control" multiple accept=".png,.jpg,.jpeg,.pdf,.txt,.doc,.docx" />
              <div id="cmp-file-list" class="attachment-list hidden"></div>
            </div>
            <div class="form-group">
              <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-size:0.88rem;">
                <input id="cmp-anon" type="checkbox" />
                <span>${esc(t("anonymous_report", "Submit Anonymously (Restricts student identity for sensitive concerns)"))}</span>
              </label>
            </div>
            <div id="dup-warning-container" class="hidden" style="margin-bottom:14px;"></div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <button type="button" id="preview-triage-btn" class="btn btn-secondary">${esc(t("preview_triage", "Preview AI Triage"))}</button>
              <button type="submit" id="cmp-submit-btn" class="btn btn-primary">${esc(t("submit_button", "Submit Complaint"))}</button>
            </div>
          </form>
        </div>

        <div class="card" id="triage-preview-panel">
          <h3 class="card-title" style="margin-bottom:10px;">Live AI Triage Analysis</h3>
          <p style="font-size:0.86rem;color:var(--text-muted);margin-bottom:14px;">Click "Preview AI Triage" or submit to see category prediction, sentiment, urgency, duplicate check, and predicted SLA.</p>
          <div id="triage-preview-body" style="font-size:0.88rem;color:var(--text-muted);">Waiting for complaint input...</div>
        </div>
      </div>`;

    const ALLOWED_EXTS = [".png", ".jpg", ".jpeg", ".pdf", ".txt", ".doc", ".docx"];
    const MAX_FILE_BYTES = 5 * 1024 * 1024;
    let selectedFiles = [];

    const renderSelectedFiles = () => {
      const box = $("#cmp-file-list");
      if (!selectedFiles.length) {
        box.innerHTML = "";
        box.classList.add("hidden");
        return;
      }
      box.classList.remove("hidden");
      box.innerHTML = selectedFiles
        .map((file, idx) => {
          const ext = (file.name.split(".").pop() || "FILE").toUpperCase().slice(0, 4);
          const isImg = file.type.startsWith("image/") || ["PNG", "JPG", "JPEG"].includes(ext);
          const previewUrl = isImg ? URL.createObjectURL(file) : null;
          const sizeStr = file.size >= 1024 * 1024 ? `${(file.size / (1024 * 1024)).toFixed(2)} MB` : `${Math.max(1, Math.round(file.size / 1024))} KB`;
          return `
            <div class="attachment-chip">
              ${previewUrl ? `<img src="${previewUrl}" alt="${esc(file.name)}" class="attachment-thumb" />` : `<div class="attachment-ext-badge">${esc(ext)}</div>`}
              <div style="min-width:0;flex:1;">
                <div style="font-weight:600;color:var(--navy-900);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${esc(file.name)}">${esc(file.name)}</div>
                <div style="font-size:0.75rem;color:var(--text-muted);">${sizeStr}</div>
              </div>
              <button type="button" class="btn btn-outline btn-sm" style="padding:3px 7px;font-size:0.75rem;" data-remove-file="${idx}" title="Remove file">✕</button>
            </div>`;
        })
        .join("");

      box.querySelectorAll("[data-remove-file]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-remove-file"));
          selectedFiles.splice(idx, 1);
          renderSelectedFiles();
        });
      });
    };

    $("#cmp-file").addEventListener("change", () => {
      const incoming = Array.from($("#cmp-file").files || []);
      for (const f of incoming) {
        const dotIdx = f.name.lastIndexOf(".");
        const ext = dotIdx >= 0 ? f.name.slice(dotIdx).toLowerCase() : "";
        if (!ALLOWED_EXTS.includes(ext)) {
          toast(`Unsupported file '${f.name}'. Allowed: PDF, JPG, JPEG, PNG, DOCX, DOC, TXT.`, "error");
          continue;
        }
        if (f.size === 0) {
          toast(`File '${f.name}' is empty.`, "error");
          continue;
        }
        if (f.size > MAX_FILE_BYTES) {
          toast(`File '${f.name}' exceeds the 5 MB limit.`, "error");
          continue;
        }
        if (selectedFiles.length >= 5) {
          toast("Maximum 5 attachments allowed per complaint.", "error");
          break;
        }
        if (!selectedFiles.some((x) => x.name === f.name && x.size === f.size)) {
          selectedFiles.push(f);
        }
      }
      $("#cmp-file").value = "";
      renderSelectedFiles();
    });

    const renderDuplicateWarningBox = (candidates) => {
      const box = $("#dup-warning-container");
      if (!box) return;
      if (!candidates || !candidates.length) {
        box.innerHTML = "";
        box.classList.add("hidden");
        return;
      }
      box.innerHTML = `
        <div class="alert alert-warn" style="margin:0;padding:12px 14px;">
          <div style="font-weight:700;margin-bottom:6px;">Possible Duplicate Complaint Detected</div>
          <div style="font-size:0.84rem;margin-bottom:8px;">You already have similar existing complaint(s). Review before submitting, or continue if this is a separate issue:</div>
          ${candidates.map((cand) => `
            <div style="padding:8px 10px;background:#fff;border:1px solid #fde68a;border-radius:8px;margin-bottom:6px;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <strong>${esc(cand.ticket_id)} — ${esc(cand.title)}</strong>
                <button type="button" class="btn btn-outline btn-sm" data-dup-view="${esc(cand.ticket_id)}">View Existing Complaint</button>
              </div>
              <div style="font-size:0.78rem;color:#475569;margin-top:3px;">
                Category: <strong>${esc(cand.category)}</strong> • Department: <strong>${esc(cand.department)}</strong> • Status: <strong>${esc(cand.status)}</strong> • Similarity: <strong>${Math.round((cand.similarity_score || 0) * 100)}%</strong>
              </div>
              <div style="font-size:0.8rem;color:#334155;margin-top:4px;">${esc(cand.description || "")}</div>
            </div>`).join("")}
        </div>`;
      box.classList.remove("hidden");
      box.querySelectorAll("[data-dup-view]").forEach((btn) => {
        btn.addEventListener("click", () => openTicketModal(btn.getAttribute("data-dup-view")));
      });
    };

    const runPreviewAnalysis = async (silent = false) => {
      const titleVal = $("#cmp-title").value.trim();
      const descVal = $("#cmp-desc").value.trim();
      if (descVal.length < 5) {
        renderDuplicateWarningBox([]);
        return null;
      }
      try {
        const res = await api("/api/complaints/preview-triage", {
          method: "POST",
          body: JSON.stringify({
            title: titleVal,
            description: descVal,
            category: $("#cmp-category").value,
            priority: $("#cmp-priority").value,
            department_id: $("#cmp-dept").value || null,
          }),
        });
        $("#triage-preview-body").innerHTML = renderTriagePreviewCard(res);
        $("#triage-preview-body").querySelectorAll("[data-dup-view]").forEach((btn) => {
          btn.addEventListener("click", () => openTicketModal(btn.getAttribute("data-dup-view")));
        });
        renderDuplicateWarningBox(res.duplicate_candidates || []);
        return res;
      } catch (err) {
        if (!silent) toast(err.message, "error");
        return null;
      }
    };

    let dupTimer = null;
    const scheduleDuplicateCheck = () => {
      if (dupTimer) clearTimeout(dupTimer);
      dupTimer = setTimeout(() => { runPreviewAnalysis(true); }, 350);
    };
    $("#cmp-title").addEventListener("input", scheduleDuplicateCheck);
    $("#cmp-desc").addEventListener("input", scheduleDuplicateCheck);
    $("#cmp-category").addEventListener("change", scheduleDuplicateCheck);
    $("#cmp-dept").addEventListener("change", scheduleDuplicateCheck);

    $("#preview-triage-btn").addEventListener("click", async () => {
      if ($("#cmp-desc").value.trim().length < 5) {
        toast("Enter at least 5 characters in the description to preview AI Triage.", "error");
        return;
      }
      await runPreviewAnalysis(false);
    });

    $("#submit-complaint-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (isSubmitting) return;

      if ($("#cmp-title").value.trim().length < 3 || $("#cmp-desc").value.trim().length < 5) {
        toast(t("err_short_complaint", "Please enter a title (3+ chars) and description (5+ chars)."), "error");
        return;
      }

      isSubmitting = true;
      const submitBtn = $("#cmp-submit-btn");
      submitBtn.disabled = true;

      try {
        const fd = new FormData();
        fd.append("title", $("#cmp-title").value.trim());
        fd.append("description", $("#cmp-desc").value.trim());
        fd.append("category", $("#cmp-category").value);
        fd.append("priority", $("#cmp-priority").value);
        fd.append("department_id", $("#cmp-dept").value);
        fd.append("preferred_language", $("#cmp-lang").value);
        fd.append("is_anonymous", $("#cmp-anon").checked ? "true" : "false");
        fd.append("submission_channel", "web");
        for (const f of selectedFiles) {
          fd.append("attachments", f);
        }
        const res = await api("/api/complaints", { method: "POST", body: fd });
        toast(res.message, "success");
        await refreshNotificationsBadge();
        openTicketModal(res.complaint.ticket_id);
        navigate("requests");
      } catch (err) {
        toast(err.message, "error");
        isSubmitting = false;
        submitBtn.disabled = false;
      }
    });
  }

  function renderTriagePreviewCard(tr) {
    return `
      <div style="display:flex;flex-direction:column;gap:10px;">
        <div><strong>Category:</strong> <span class="badge badge-low">${esc(tr.predicted_category)}</span> (${Math.round(tr.confidence_score * 100)}%)</div>
        <div><strong>Priority:</strong> <span class="${badgeClass(tr.predicted_priority)}">${esc(tr.predicted_priority)}</span></div>
        <div><strong>Routed Department:</strong> ${esc(tr.predicted_department)} (${esc(tr.assignment_group)})</div>
        <div><strong>Sentiment:</strong> ${esc(tr.sentiment)} • <strong>Urgency:</strong> ${esc(tr.urgency_level)} (${tr.urgency_score})</div>
        <div><strong>Expected Resolution:</strong> ${formatDate(tr.expected_resolution_at)}</div>
        ${(tr.duplicate_candidates && tr.duplicate_candidates.length)
          ? tr.duplicate_candidates.map((cand) => `
              <div class="alert alert-warn" style="margin:0;">
                Possible duplicate of <strong>${esc(cand.ticket_id)}</strong> (${Math.round((cand.similarity_score || 0) * 100)}% similarity • ${esc(cand.status)})
                <button type="button" class="btn btn-outline btn-sm" style="margin-left:8px;" data-dup-view="${esc(cand.ticket_id)}">View</button>
              </div>`).join("")
          : (tr.duplicate_ticket_id ? `<div class="alert alert-warn" style="margin:0;">Possible duplicate of <strong>${esc(tr.duplicate_ticket_id)}</strong> (${Math.round(tr.duplicate_score * 100)}% similarity)</div>` : "")}
        <div style="font-size:0.8rem;color:var(--text-muted);">${esc(tr.explanation)}</div>
      </div>`;
  }

  // 5. AI Student Assistant
  function renderAssistantView(root) {
    if (!state.chatHistory.length) {
      state.chatHistory.push({
        sender: "bot",
        text: "Hello! I am EduMate AI Assistant. Ask me about reporting attendance issues, fee payments, tracking your ticket ID (e.g. EDU-2026-0001), or finding the right department.",
      });
    }

    root.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">${esc(t("ask_ai", "AI Student Assistant"))}</h3>
            <span style="font-size:0.82rem;color:var(--text-muted);">${esc(t("assistant_sub", "Grounded in EduMate Knowledge Base & Live Ticket Status"))}</span>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="demo-chip" data-ask="How can I report an attendance issue?">Attendance issue?</button>
            <button class="demo-chip" data-ask="How do I track my complaint?">Track complaint?</button>
            <button class="demo-chip" data-ask="Where should I report a fee payment issue?">Fee payment issue?</button>
          </div>
        </div>
        <div id="chat-box" class="chat-box"></div>
        <form id="chat-form" style="display:flex;gap:10px;">
          <input id="chat-input" class="form-control" placeholder="Ask a question in any of the 7 supported languages..." required />
          <button type="submit" class="btn btn-primary">${esc(t("send_btn", "Send"))}</button>
        </form>
      </div>`;

    function drawMessages() {
      const box = $("#chat-box");
      box.innerHTML = state.chatHistory
        .map(
          (m, idx) => `
          <div class="chat-msg ${m.sender}">
            <div style="white-space:pre-wrap;">${esc(m.text)}</div>
            ${m.sender === "bot" ? `<button type="button" class="btn btn-outline btn-sm" style="margin-top:8px;padding:3px 8px;font-size:0.75rem;" data-tts-idx="${idx}">🔊 Listen</button>` : ""}
          </div>`
        )
        .join("");
      box.scrollTop = box.scrollHeight;
      box.querySelectorAll("[data-tts-idx]").forEach((b) => {
        b.addEventListener("click", () => {
          const item = state.chatHistory[Number(b.getAttribute("data-tts-idx"))];
          speakText(item.text, state.lang);
        });
      });
    }
    drawMessages();

    async function sendQuery(q) {
      state.chatHistory.push({ sender: "user", text: q });
      drawMessages();
      try {
        const res = await api("/api/assistant/ask", {
          method: "POST",
          body: JSON.stringify({ query: q, language: state.lang }),
        });
        state.chatHistory.push({ sender: "bot", text: res.reply });
        drawMessages();
      } catch (err) {
        toast(err.message, "error");
      }
    }

    root.querySelectorAll("[data-ask]").forEach((b) => {
      b.addEventListener("click", () => sendQuery(b.getAttribute("data-ask")));
    });

    $("#chat-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const q = $("#chat-input").value.trim();
      if (!q) return;
      $("#chat-input").value = "";
      await sendQuery(q);
    });
  }

  // 6. Knowledge Base
  async function renderKnowledgeBaseView(root, initialSearch = "") {
    const categories = state.config?.categories || [];
    root.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${esc(t("knowledge_base", "Knowledge Base"))}</h3>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <input id="kb-search" class="form-control" style="width:220px;" placeholder="Search FAQs..." value="${esc(initialSearch)}" />
            <select id="kb-cat" class="lang-select">
              <option value="All">All Topics</option>
              ${categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}
            </select>
          </div>
        </div>
        <div id="kb-articles-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(310px,1fr));gap:16px;"></div>
      </div>`;

    async function loadKB() {
      const qs = new URLSearchParams({
        lang: state.lang,
        category: $("#kb-cat").value,
        q: $("#kb-search").value.trim(),
      });
      const data = await api(`/api/kb?${qs.toString()}`);
      const grid = $("#kb-articles-grid");
      const list = data.articles || [];
      if (!list.length) {
        grid.innerHTML = `<div style="color:var(--text-muted);padding:24px;">No matching Knowledge Base articles found.</div>`;
        return;
      }
      grid.innerHTML = list
        .map(
          (a) => `
        <div class="card" style="margin:0;display:flex;flex-direction:column;justify-content:space-between;">
          <div>
            <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:8px;">
              <span class="badge badge-low">${esc(a.category)}</span>
              <span style="font-size:0.76rem;color:var(--text-muted);">${esc(a.department_name)}</span>
            </div>
            <h4 style="color:var(--navy-900);margin-bottom:8px;">${esc(a.title)}</h4>
            <p style="font-size:0.87rem;color:#334155;">${esc(a.content)}</p>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-top:14px;padding-top:10px;border-top:1px solid #f1f5f9;">
            <span style="font-size:0.78rem;color:var(--text-muted);">${a.views_count} views</span>
            <button type="button" class="btn btn-secondary btn-sm" data-kb-help="${a.id}">Helpful (${a.helpful_count})</button>
          </div>
        </div>`
        )
        .join("");

      grid.querySelectorAll("[data-kb-help]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.getAttribute("data-kb-help");
          const res = await api(`/api/kb/${id}/helpful`, { method: "POST" });
          btn.textContent = `Helpful (${res.helpful_count})`;
        });
      });
    }

    $("#kb-search").addEventListener("input", loadKB);
    $("#kb-cat").addEventListener("change", loadKB);
    await loadKB();
  }

  // 7. AI Triage Dashboard
  async function renderAITriageView(root) {
    const data = await api("/api/triage/analytics");
    const b = data.benchmark;
    root.innerHTML = `
      <div class="stats-grid">
        <div class="stat-card">
          <div>
            <div class="stat-label">Total Analysed Complaints</div>
            <div class="stat-value">${data.total_analyzed}</div>
          </div>
          <div class="stat-icon">${svgIcon("cpu")}</div>
        </div>
        <div class="stat-card">
          <div>
            <div class="stat-label">Verified Holdout Test Accuracy</div>
            <div class="stat-value" style="color:var(--royal-700);">${b.accuracy_pct}%</div>
            <div style="font-size:0.74rem;color:var(--text-muted);">${b.correct_predictions}/${b.total_test_samples} test cases • F1 ${b.macro_f1}%</div>
          </div>
          <div class="stat-icon">${svgIcon("chart")}</div>
        </div>
        <div class="stat-card">
          <div>
            <div class="stat-label">Avg Classification Time</div>
            <div class="stat-value">${data.avg_classification_time_ms} ms</div>
          </div>
          <div class="stat-icon">${svgIcon("cpu")}</div>
        </div>
        <div class="stat-card">
          <div>
            <div class="stat-label">Routing Success Rate</div>
            <div class="stat-value" style="color:var(--success);">${data.routing_success_rate_pct}%</div>
          </div>
          <div class="stat-icon" style="background:var(--success-bg);color:var(--success);">${svgIcon("star")}</div>
        </div>
      </div>

      <div class="charts-grid">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Issue Categories Breakdown</h3></div>
          <div id="triage-cat-chart"></div>
        </div>
        <div class="card">
          <div class="card-header"><h3 class="card-title">Priority &amp; Sentiment Distribution</h3></div>
          <div id="triage-prio-chart"></div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Recent AI Classifications</h3>
          <span class="badge badge-low">${esc(b.model_name)}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Ticket ID</th><th>Predicted Category</th><th>Priority</th><th>Routed Department</th><th>Confidence</th><th>Sentiment</th><th>Latency</th></tr>
            </thead>
            <tbody>
              ${(data.recent_classifications || []).map((r) => `
                <tr>
                  <td><strong>${esc(r.ticket_id)}</strong></td>
                  <td>${esc(r.predicted_category)}</td>
                  <td><span class="${badgeClass(r.predicted_priority)}">${esc(r.predicted_priority)}</span></td>
                  <td>${esc(r.predicted_department)}</td>
                  <td>${Math.round(r.confidence_score * 100)}%</td>
                  <td>${esc(r.sentiment)}</td>
                  <td>${r.classification_time_ms} ms</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>`;

    EduCharts.renderBarChart($("#triage-cat-chart"), data.categories, { horizontal: true });
    EduCharts.renderDonutChart($("#triage-prio-chart"), data.priorities, {
      colors: { High: "#ef4444", Medium: "#f59e0b", Low: "#2563eb" },
    });
  }

  // 8. Department Staff Dashboard
  async function renderStaffDashboard(root) {
    const [overview, listData] = await Promise.all([api("/api/admin/overview"), api("/api/complaints")]);
    const list = listData.complaints || [];
    const overdue = list.filter((c) => c.is_overdue);

    root.innerHTML = `
      <div class="welcome-banner">
        <div>
          <h2>Department Operations — ${esc(state.user.full_name)}</h2>
          <p>${esc(state.user.staff_profile?.department_name || "Assigned Support Group")} • Manage queues, SLAs, and student resolutions.</p>
        </div>
        <button class="btn btn-outline" style="background:#fff;color:var(--royal-700);" id="staff-esc-btn">View Escalations</button>
      </div>

      <div class="stats-grid">
        <div class="stat-card"><div><div class="stat-label">${esc(t("total_complaints", "Department Tickets"))}</div><div class="stat-value">${overview.total_requests}</div></div><div class="stat-icon">${svgIcon("list")}</div></div>
        <div class="stat-card"><div><div class="stat-label">${esc(t("pending_complaints", "Pending Queue"))}</div><div class="stat-value" style="color:var(--warning);">${overview.pending_requests}</div></div><div class="stat-icon" style="background:var(--warning-bg);color:var(--warning);">${svgIcon("alert")}</div></div>
        <div class="stat-card"><div><div class="stat-label">${esc(t("resolved_complaints", "Resolved"))}</div><div class="stat-value" style="color:var(--success);">${overview.resolved_requests}</div></div><div class="stat-icon" style="background:var(--success-bg);color:var(--success);">${svgIcon("star")}</div></div>
        <div class="stat-card"><div><div class="stat-label">${esc(t("overdue_sla", "Overdue SLA"))}</div><div class="stat-value" style="color:var(--danger);">${overdue.length}</div></div><div class="stat-icon" style="background:var(--danger-bg);color:var(--danger);">${svgIcon("alert")}</div></div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Active Department Queue</h3>
          <button class="btn btn-secondary btn-sm" id="staff-all-btn">Filter &amp; Search All</button>
        </div>
        ${renderComplaintTable(list.slice(0, 10))}
      </div>`;

    $("#staff-esc-btn").addEventListener("click", () => navigate("escalations"));
    $("#staff-all-btn").addEventListener("click", () => navigate("assigned"));
    bindTicketOpenButtons(root);
  }

  // 9. Admin Dashboard & Analytics
  async function renderAdminDashboard(root, analyticsOnly = false) {
    const overview = await api("/api/admin/overview");
    root.innerHTML = `
      ${!analyticsOnly ? `
      <div class="welcome-banner">
        <div>
          <h2>EduMate Admin Command Center</h2>
          <p>Real-time campus triage metrics, department SLA performance, and student satisfaction.</p>
        </div>
        <a class="btn btn-outline" style="background:#fff;color:var(--royal-700);" href="/api/admin/reports/export">Export CSV Report</a>
      </div>` : ""}

      <div class="stats-grid">
        <div class="stat-card"><div><div class="stat-label">${esc(t("total_requests", "Total Requests"))}</div><div class="stat-value">${overview.total_requests}</div></div><div class="stat-icon">${svgIcon("list")}</div></div>
        <div class="stat-card"><div><div class="stat-label">${esc(t("resolved_requests", "Resolved Requests"))}</div><div class="stat-value" style="color:var(--success);">${overview.resolved_requests}</div></div><div class="stat-icon" style="background:var(--success-bg);color:var(--success);">${svgIcon("star")}</div></div>
        <div class="stat-card"><div><div class="stat-label">${esc(t("pending_requests", "Pending Requests"))}</div><div class="stat-value" style="color:var(--warning);">${overview.pending_requests}</div></div><div class="stat-icon" style="background:var(--warning-bg);color:var(--warning);">${svgIcon("alert")}</div></div>
        <div class="stat-card"><div><div class="stat-label">${esc(t("avg_satisfaction", "Avg Satisfaction Rating"))}</div><div class="stat-value" style="color:var(--royal-700);">${overview.avg_satisfaction_rating} / 5</div></div><div class="stat-icon">${svgIcon("star")}</div></div>
      </div>

      <div class="charts-grid">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Weekly Request &amp; Resolution Trends</h3></div>
          <div id="admin-weekly-chart"></div>
        </div>
        <div class="card">
          <div class="card-header"><h3 class="card-title">Department-wise Complaints</h3></div>
          <div id="admin-dept-chart"></div>
        </div>
        <div class="card">
          <div class="card-header"><h3 class="card-title">Complaint Categories</h3></div>
          <div id="admin-cat-chart"></div>
        </div>
        <div class="card">
          <div class="card-header"><h3 class="card-title">Priority Distribution</h3></div>
          <div id="admin-prio-chart"></div>
        </div>
      </div>`;

    EduCharts.renderTrendChart(
      $("#admin-weekly-chart"),
      overview.weekly_trends.labels,
      overview.weekly_trends.submitted,
      overview.weekly_trends.resolved
    );
    EduCharts.renderBarChart($("#admin-dept-chart"), overview.department_wise);
    EduCharts.renderBarChart($("#admin-cat-chart"), overview.category_wise, { horizontal: true });
    EduCharts.renderDonutChart($("#admin-prio-chart"), overview.priority_distribution, {
      colors: { High: "#ef4444", Medium: "#f59e0b", Low: "#2563eb" },
    });
  }

  // 10. Escalation Dashboard
  async function renderEscalationsView(root) {
    const data = await api("/api/escalations");
    root.innerHTML = `
      <div class="stats-grid" style="grid-template-columns:repeat(3,minmax(0,1fr));">
        <div class="stat-card"><div><div class="stat-label">Overdue &amp; Escalated</div><div class="stat-value" style="color:var(--danger);">${data.overdue_count}</div></div><div class="stat-icon" style="background:var(--danger-bg);color:var(--danger);">${svgIcon("alert")}</div></div>
        <div class="stat-card"><div><div class="stat-label">Active High-Priority</div><div class="stat-value" style="color:var(--warning);">${data.high_priority_count}</div></div><div class="stat-icon" style="background:var(--warning-bg);color:var(--warning);">${svgIcon("alert")}</div></div>
        <div class="stat-card"><div><div class="stat-label">Escalated Today</div><div class="stat-value">${data.escalated_today}</div></div><div class="stat-icon">${svgIcon("cpu")}</div></div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Overdue &amp; Escalated Tickets</h3></div>
        ${renderComplaintTable(data.overdue_tickets, "No overdue tickets right now.")}
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Escalation History</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Ticket ID</th><th>Department</th><th>Escalated By</th><th>Level</th><th>Reason</th><th>Timestamp</th></tr></thead>
            <tbody>
              ${(data.escalation_history || []).map((h) => `
                <tr>
                  <td><strong>${esc(h.ticket_id)}</strong></td>
                  <td>${esc(h.department_name)}</td>
                  <td>${esc(h.escalated_by)} ${h.is_auto_escalated ? `<span class="badge badge-high">Auto SLA</span>` : ""}</td>
                  <td>Level ${h.escalation_level}</td>
                  <td>${esc(h.reason)}</td>
                  <td>${formatDate(h.escalated_at)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>`;
    bindTicketOpenButtons(root);
  }

  // 11. Notifications
  async function renderNotificationsView(root) {
    const data = await api("/api/notifications");
    updateNotifBadge(data.unread_count || 0);
    const list = data.notifications || [];
    root.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${esc(t("notifications", "Notifications"))} (${data.unread_count} unread)</h3>
          <button class="btn btn-secondary btn-sm" id="mark-all-read-btn">${esc(t("msg_mark_all_read", "Mark All Read"))}</button>
        </div>
        ${!list.length ? `<div style="padding:24px;color:var(--text-muted);">${esc(t("msg_no_notifs", "No notifications yet."))}</div>` : `
          <div style="display:flex;flex-direction:column;gap:10px;">
            ${list.map((n) => `
              <div style="padding:13px 15px;border-radius:12px;border:1px solid ${n.is_read ? "var(--border)" : "var(--border-blue)"};background:${n.is_read ? "#fff" : "var(--sky-50)"};display:flex;justify-content:space-between;align-items:center;gap:12px;">
                <div>
                  <div style="font-weight:700;color:var(--navy-900);">${esc(n.title)}</div>
                  <div style="font-size:0.87rem;color:#334155;">${esc(n.message)}</div>
                  <div style="font-size:0.75rem;color:var(--text-muted);margin-top:4px;">${formatDate(n.created_at)}</div>
                </div>
                ${!n.is_read ? `<button class="btn btn-outline btn-sm" data-read-notif="${n.id}">Mark Read</button>` : `<span class="badge badge-submitted">Read</span>`}
              </div>`).join("")}
          </div>`}
      </div>`;

    $("#mark-all-read-btn").addEventListener("click", async () => {
      await api("/api/notifications/read-all", { method: "POST" });
      renderNotificationsView(root);
    });
    root.querySelectorAll("[data-read-notif]").forEach((b) => {
      b.addEventListener("click", async () => {
        await api(`/api/notifications/${b.getAttribute("data-read-notif")}/read`, { method: "POST" });
        renderNotificationsView(root);
      });
    });
  }

  // 12. Feedback (Student vs Admin/Staff)
  async function renderFeedbackView(root) {
    const data = await api("/api/feedback");
    if (state.user.role === "student") {
      const eligible = data.eligible_tickets || [];
      let selectedRating = 5;
      let selectedDeptRating = 5;

      root.innerHTML = `
        <div class="card">
          <h3 class="card-title" style="margin-bottom:12px;">${esc(t("msg_rate_resolved", "Rate a Resolved Complaint"))}</h3>
          ${!eligible.length ? `<div class="alert alert-info">You have no pending resolved tickets awaiting feedback.</div>` : `
            <form id="feedback-form">
              <div class="form-group">
                <label class="form-label">Select Resolved Ticket</label>
                <select id="fb-ticket" class="form-control">
                  ${eligible.map((c) => `<option value="${esc(c.ticket_id)}">${esc(c.ticket_id)} — ${esc(c.title)} (${esc(c.department_name)})</option>`).join("")}
                </select>
              </div>
              <div class="form-row">
                <div class="form-group">
                  <label class="form-label">Overall Experience (1-5 Stars)</label>
                  <div id="stars-overall" class="star-rating">
                    ${[1, 2, 3, 4, 5].map((n) => `<button type="button" class="star-btn active" data-star="${n}">★</button>`).join("")}
                  </div>
                </div>
                <div class="form-group">
                  <label class="form-label">Department Service Rating (1-5)</label>
                  <select id="fb-dept-rating" class="form-control">
                    <option value="5">5 - Excellent</option><option value="4">4 - Good</option><option value="3">3 - Average</option><option value="2">2 - Poor</option><option value="1">1 - Very Poor</option>
                  </select>
                </div>
              </div>
              <div class="form-group">
                <label style="display:flex;align-items:center;gap:8px;"><input id="fb-sat" type="checkbox" checked /> I am satisfied with the resolution</label>
              </div>
              <div class="form-group">
                <label class="form-label">Written Feedback</label>
                <textarea id="fb-comment" class="form-control" rows="3" placeholder="Share how the department handled your request..."></textarea>
              </div>
              <button type="submit" class="btn btn-primary">${esc(t("msg_submit_feedback", "Submit Feedback"))}</button>
            </form>`}
        </div>
        <div class="card">
          <h3 class="card-title" style="margin-bottom:12px;">Your Submitted Reviews</h3>
          ${!(data.submitted_reviews || []).length ? `<p style="color:var(--text-muted);">No feedback submitted yet.</p>` : `
            <table><thead><tr><th>Ticket ID</th><th>Department</th><th>Rating</th><th>Comment</th></tr></thead>
            <tbody>${data.submitted_reviews.map((r) => `<tr><td><strong>${esc(r.ticket_id)}</strong></td><td>${esc(r.department_name)}</td><td>${"★".repeat(r.rating)}</td><td>${esc(r.comment || "")}</td></tr>`).join("")}</tbody></table>`}
        </div>`;

      if (eligible.length) {
        root.querySelectorAll("[data-star]").forEach((btn) => {
          btn.addEventListener("click", () => {
            selectedRating = Number(btn.getAttribute("data-star"));
            root.querySelectorAll("[data-star]").forEach((b) => {
              b.classList.toggle("active", Number(b.getAttribute("data-star")) <= selectedRating);
            });
          });
        });
        $("#feedback-form").addEventListener("submit", async (e) => {
          e.preventDefault();
          try {
            const res = await api("/api/feedback", {
              method: "POST",
              body: JSON.stringify({
                ticket_id: $("#fb-ticket").value,
                rating: selectedRating,
                department_rating: Number($("#fb-dept-rating").value),
                resolution_satisfied: $("#fb-sat").checked,
                comment: $("#fb-comment").value.trim(),
              }),
            });
            toast(res.message, "success");
            renderFeedbackView(root);
          } catch (err) {
            toast(err.message, "error");
          }
        });
      }
      return;
    }

    // Admin / Staff Feedback Analytics
    root.innerHTML = `
      <div class="stats-grid">
        <div class="stat-card"><div><div class="stat-label">Average Rating</div><div class="stat-value">${data.average_rating} / 5</div></div><div class="stat-icon">${svgIcon("star")}</div></div>
        <div class="stat-card"><div><div class="stat-label">Total Reviews</div><div class="stat-value">${data.total_reviews}</div></div><div class="stat-icon">${svgIcon("list")}</div></div>
        <div class="stat-card"><div><div class="stat-label">Positive (4-5 ★)</div><div class="stat-value" style="color:var(--success);">${data.positive_count}</div></div><div class="stat-icon" style="background:var(--success-bg);color:var(--success);">${svgIcon("star")}</div></div>
        <div class="stat-card"><div><div class="stat-label">Needs Attention (1-2 ★)</div><div class="stat-value" style="color:var(--danger);">${data.negative_count}</div></div><div class="stat-icon" style="background:var(--danger-bg);color:var(--danger);">${svgIcon("alert")}</div></div>
      </div>
      <div class="charts-grid">
        <div class="card"><h3 class="card-title" style="margin-bottom:12px;">Department-wise Ratings</h3><div id="fb-dept-chart"></div></div>
        <div class="card"><h3 class="card-title" style="margin-bottom:12px;">Sentiment Split</h3><div id="fb-split-chart"></div></div>
      </div>
      <div class="card">
        <h3 class="card-title" style="margin-bottom:12px;">Student Feedback Reviews</h3>
        <div class="table-wrap"><table><thead><tr><th>Ticket ID</th><th>Student</th><th>Department</th><th>Rating</th><th>Comment</th></tr></thead>
          <tbody>${(data.reviews || []).map((r) => `<tr><td><strong>${esc(r.ticket_id)}</strong></td><td>${esc(r.student_name)}</td><td>${esc(r.department_name)}</td><td>${"★".repeat(r.rating)}</td><td>${esc(r.comment || "")}</td></tr>`).join("")}</tbody></table></div>
      </div>`;
    EduCharts.renderBarChart($("#fb-dept-chart"), data.department_ratings, { horizontal: true });
    EduCharts.renderDonutChart($("#fb-split-chart"), { Positive: data.positive_count, Neutral: data.neutral_count, Negative: data.negative_count }, { colors: { Positive: "#10b981", Neutral: "#f59e0b", Negative: "#ef4444" } });
  }

  // 13. Profile View
  function renderProfileView(root) {
    const u = state.user;
    root.innerHTML = `
      <div class="card" style="max-width:640px;">
        <h3 class="card-title" style="margin-bottom:14px;">Profile &amp; Preferences</h3>
        <form id="profile-form">
          <div class="form-group"><label class="form-label">Full Name</label><input id="prof-name" class="form-control" value="${esc(u.full_name)}" required /></div>
          <div class="form-group"><label class="form-label">Email</label><input class="form-control" value="${esc(u.email)}" disabled /></div>
          <div class="form-group">
            <label class="form-label">${esc(t("preferred_language", "Preferred Language"))}</label>
            <select id="prof-lang" class="form-control">
              ${langOptionsHtml(u.preferred_language || "en")}
            </select>
          </div>
          ${u.student_profile ? `
            <div class="form-row">
              <div class="form-group"><label class="form-label">${esc(t("roll_number", "Roll Number"))}</label><input class="form-control" value="${esc(u.student_profile.roll_number || "")}" disabled /></div>
              <div class="form-group"><label class="form-label">Program</label><input id="prof-program" class="form-control" value="${esc(u.student_profile.program || "")}" /></div>
            </div>` : ""}
          <button type="submit" class="btn btn-primary">${esc(t("save_changes", "Save Changes"))}</button>
        </form>
      </div>`;

    $("#profile-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const res = await api("/api/auth/profile", {
        method: "PUT",
        body: JSON.stringify({
          full_name: $("#prof-name").value.trim(),
          preferred_language: $("#prof-lang").value,
          program: $("#prof-program")?.value,
        }),
      });
      state.user = res.user;
      state.lang = res.user.preferred_language;
      $("#app-lang-select").value = state.lang;
      $("#user-name-top").textContent = res.user.full_name;
      applyStaticI18n();
      renderSidebar();
      toast("Profile updated.", "success");
    });
  }

  // 14. Admin Users & Departments & Reports & Settings
  async function renderAdminUsersView(root) {
    const [uData, dData] = await Promise.all([api("/api/admin/users"), api("/api/admin/departments")]);
    const depts = dData.departments || [];
    root.innerHTML = `
      <div class="card">
        <h3 class="card-title" style="margin-bottom:12px;">Provision Student, Staff, or Authorized Admin Account</h3>
        <form id="admin-create-user-form" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;align-items:end;">
          <div><label class="form-label">Full Name</label><input id="au-name" class="form-control" required /></div>
          <div><label class="form-label">College Email</label><input id="au-email" type="email" class="form-control" placeholder="name@edumate.edu" required /></div>
          <div><label class="form-label">Password</label><input id="au-pw" type="password" class="form-control" placeholder="Min 8 + number" required /></div>
          <div><label class="form-label">Role</label><select id="au-role" class="form-control"><option value="student">Student</option><option value="staff">Department Staff</option><option value="admin">Admin (Authorized)</option></select></div>
          <div id="au-roll-wrap"><label class="form-label">Roll Number</label><input id="au-roll" class="form-control" placeholder="e.g., 26CS1001" /></div>
          <div id="au-dept-wrap" style="display:none;"><label class="form-label">Department</label><select id="au-dept" class="form-control">${depts.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join("")}</select></div>
          <div id="au-admin-auth-wrap" style="display:none;"><label class="form-label">Admin Authorization</label><input id="au-admin-auth" type="password" class="form-control" placeholder="Your admin password or key" /></div>
          <button type="submit" class="btn btn-primary">Create Account</button>
        </form>
      </div>
      <div class="card">
        <h3 class="card-title" style="margin-bottom:12px;">Registered Users (${(uData.users || []).length})</h3>
        <div class="table-wrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Department / Roll</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>${(uData.users || []).map((u) => `
          <tr>
            <td><strong>${esc(u.full_name)}</strong></td>
            <td>${esc(u.email)}</td>
            <td><span class="badge badge-low">${esc(u.role)}</span></td>
            <td>${esc(u.staff_profile?.department_name || u.student_profile?.roll_number || "—")}</td>
            <td><span class="badge ${u.is_active ? "badge-resolved" : "badge-high"}">${u.is_active ? "Active" : "Inactive"}</span></td>
            <td>${u.id !== state.user.id ? `<button class="btn btn-outline btn-sm" data-toggle-user="${u.id}" data-active="${u.is_active ? "0" : "1"}">${u.is_active ? "Deactivate" : "Activate"}</button>` : "Current Admin"}</td>
          </tr>`).join("")}</tbody></table></div>
      </div>`;

    $("#au-role").addEventListener("change", () => {
      const r = $("#au-role").value;
      $("#au-dept-wrap").style.display = r === "staff" ? "block" : "none";
      $("#au-roll-wrap").style.display = r === "student" ? "block" : "none";
      $("#au-admin-auth-wrap").style.display = r === "admin" ? "block" : "none";
    });

    $("#admin-create-user-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/admin/users", {
          method: "POST",
          body: JSON.stringify({
            full_name: $("#au-name").value.trim(),
            email: $("#au-email").value.trim(),
            password: $("#au-pw").value,
            role: $("#au-role").value,
            roll_number: $("#au-roll").value.trim(),
            department_id: $("#au-dept").value,
            admin_auth: $("#au-admin-auth").value.trim(),
          }),
        });
        toast("User account created.", "success");
        renderAdminUsersView(root);
      } catch (err) {
        toast(err.message, "error");
      }
    });

    root.querySelectorAll("[data-toggle-user]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api(`/api/admin/users/${btn.getAttribute("data-toggle-user")}`, {
          method: "PATCH",
          body: JSON.stringify({ is_active: btn.getAttribute("data-active") === "1" }),
        });
        renderAdminUsersView(root);
      });
    });
  }

  async function renderAdminDepartmentsView(root) {
    const data = await api("/api/admin/departments");
    root.innerHTML = `
      <div class="card">
        <h3 class="card-title" style="margin-bottom:12px;">Add Support Department</h3>
        <form id="add-dept-form" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;align-items:end;">
          <div><label class="form-label">Department Name</label><input id="nd-name" class="form-control" required /></div>
          <div><label class="form-label">Code</label><input id="nd-code" class="form-control" placeholder="e.g., SPORTS" required /></div>
          <div><label class="form-label">ServiceNow Group</label><input id="nd-group" class="form-control" placeholder="SN-Sports-Ops" /></div>
          <div><label class="form-label">SLA Hours</label><input id="nd-sla" type="number" class="form-control" value="48" /></div>
          <button type="submit" class="btn btn-primary">Create</button>
        </form>
      </div>
      <div class="card">
        <h3 class="card-title" style="margin-bottom:12px;">Campus Support Departments</h3>
        <div class="table-wrap"><table><thead><tr><th>Name</th><th>Code</th><th>Assignment Group</th><th>Default SLA</th><th>Staff</th><th>Tickets</th></tr></thead>
        <tbody>${(data.departments || []).map((d) => `<tr><td><strong>${esc(d.name)}</strong></td><td>${esc(d.code)}</td><td>${esc(d.assignment_group)}</td><td>${d.default_sla_hours}h</td><td>${d.staff_count}</td><td>${d.ticket_count}</td></tr>`).join("")}</tbody></table></div>
      </div>`;

    $("#add-dept-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/admin/departments", {
          method: "POST",
          body: JSON.stringify({
            name: $("#nd-name").value.trim(),
            code: $("#nd-code").value.trim(),
            assignment_group: $("#nd-group").value.trim(),
            default_sla_hours: Number($("#nd-sla").value || 48),
          }),
        });
        toast("Department added.", "success");
        renderAdminDepartmentsView(root);
      } catch (err) {
        toast(err.message, "error");
      }
    });
  }

  async function renderReportsView(root) {
    const overview = await api("/api/admin/overview");
    root.innerHTML = `
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Reports &amp; Data Export</h3>
          <a href="/api/admin/reports/export" class="btn btn-primary">Download Full CSV Report</a>
        </div>
        <p style="color:var(--text-muted);font-size:0.9rem;margin-bottom:14px;">All metrics below are calculated directly from live SQLite/SQLAlchemy records.</p>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:14px;">
          <div style="padding:14px;background:var(--sky-50);border-radius:12px;"><div>Total Requests</div><strong style="font-size:1.5rem;">${overview.total_requests}</strong></div>
          <div style="padding:14px;background:var(--success-bg);border-radius:12px;"><div>Resolved</div><strong style="font-size:1.5rem;">${overview.resolved_requests}</strong></div>
          <div style="padding:14px;background:var(--warning-bg);border-radius:12px;"><div>Pending</div><strong style="font-size:1.5rem;">${overview.pending_requests}</strong></div>
        </div>
      </div>`;
  }

  async function renderSettingsView(root) {
    if (state.user.role === "staff") {
      return renderProfileView(root);
    }
    const [slaData, setData] = await Promise.all([api("/api/admin/slas"), api("/api/admin/settings")]);
    root.innerHTML = `
      <div class="card">
        <h3 class="card-title" style="margin-bottom:12px;">SLA Resolution Deadlines</h3>
        <div class="table-wrap"><table><thead><tr><th>SLA Policy</th><th>Priority</th><th>Resolution Hours</th><th>Escalate After</th><th>Save</th></tr></thead>
        <tbody>${(slaData.slas || []).map((s) => `
          <tr>
            <td><strong>${esc(s.name)}</strong></td>
            <td><span class="${badgeClass(s.priority)}">${esc(s.priority)}</span></td>
            <td><input type="number" class="form-control" style="width:90px;" id="sla-res-${s.id}" value="${s.resolution_hours}" /></td>
            <td><input type="number" class="form-control" style="width:90px;" id="sla-esc-${s.id}" value="${s.escalation_after_hours}" /></td>
            <td><button class="btn btn-secondary btn-sm" data-save-sla="${s.id}">Update</button></td>
          </tr>`).join("")}</tbody></table></div>
      </div>
      <div class="card">
        <h3 class="card-title" style="margin-bottom:12px;">Platform Configuration &amp; Integrations</h3>
        <div style="display:flex;flex-direction:column;gap:10px;margin-bottom:16px;">
          ${(setData.settings || []).map((st) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:10px;border:1px solid var(--border);border-radius:10px;">
              <div><strong>${esc(st.key)}</strong><div style="font-size:0.8rem;color:var(--text-muted);">${esc(st.description || "")}</div></div>
              <select class="lang-select" data-setting-key="${esc(st.key)}">
                ${st.key === "default_language"
                  ? langOptionsHtml(st.value)
                  : `<option value="true" ${st.value === "true" ? "selected" : ""}>Enabled</option><option value="false" ${st.value === "false" ? "selected" : ""}>Disabled</option>`}
              </select>
            </div>`).join("")}
        </div>
        <button id="save-settings-btn" class="btn btn-primary">Save Settings</button>
        <div class="alert alert-info" style="margin-top:16px;margin-bottom:0;">
          <strong>Integration Status:</strong>
          External AI: <strong>${state.config?.integrations?.external_ai_configured ? "Connected" : "Local TF-IDF + Naive Bayes ML Fallback"}</strong> •
          Translation API: <strong>${state.config?.integrations?.translate_api_configured ? "Configured" : "Built-in Domain Phrasebook & Lexicon"}</strong> •
          Google OAuth: <strong>${state.config?.integrations?.google_oauth_configured ? "Configured" : "Not Configured"}</strong> •
          ServiceNow API: <strong>${state.config?.integrations?.servicenow_configured ? "Connected" : "Integration-Ready Schema Mode"}</strong>
        </div>
      </div>`;

    root.querySelectorAll("[data-save-sla]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.getAttribute("data-save-sla"));
        await api("/api/admin/slas", {
          method: "PUT",
          body: JSON.stringify({
            id,
            resolution_hours: Number($(`#sla-res-${id}`).value),
            escalation_after_hours: Number($(`#sla-esc-${id}`).value),
          }),
        });
        toast("SLA deadline updated.", "success");
      });
    });

    $("#save-settings-btn").addEventListener("click", async () => {
      const payload = {};
      root.querySelectorAll("[data-setting-key]").forEach((sel) => {
        payload[sel.getAttribute("data-setting-key")] = sel.value;
      });
      await api("/api/admin/settings", { method: "PUT", body: JSON.stringify({ settings: payload }) });
      toast("Settings saved.", "success");
    });
  }

  // 15. Smart Campus Navigation
  async function renderCampusNavView(root) {
    const data = await api("/api/campus/map");
    const cfg = data.config || {};
    const allLocations = data.locations || [];
    const allPaths = data.paths || [];
    const categories = data.categories || [];
    const isAdmin = state.user?.role === "admin";

    let selectedLocId = allLocations[0]?.id || null;
    let startId = allLocations[0]?.id || "";
    let destId = allLocations[1]?.id || allLocations[0]?.id || "";
    let activeRoute = null;
    let pickCoordsMode = false;

    const locById = Object.fromEntries(allLocations.map((l) => [l.id, l]));

    root.innerHTML = `
      ${cfg.is_sample_data ? `
        <div class="alert alert-warn" style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
          <div>
            <strong>${esc(cfg.map_title || "Sample Campus Map")}:</strong>
            ${esc(t("sample_map_notice", "Sample Campus Data Active: These locations and routes are illustrative demo placeholders, not actual college directions. Administrators can upload a real campus map and configure verified coordinates."))}
          </div>
          ${isAdmin ? `<a href="#campus-admin-panel" class="btn btn-secondary btn-sm">${esc(t("manage_campus_map", "Campus Map Manager"))}</a>` : ""}
        </div>` : `
        <div class="alert alert-info" style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
          <div><strong>${esc(cfg.map_title || "Verified Campus Map")}</strong> — ${esc(t("campus_nav_sub", "Interactive campus map, location directory, and shortest/accessible walking directions"))}</div>
          <span class="badge badge-resolved">Verified Campus Data</span>
        </div>`}

      <div class="campus-layout">
        <div class="card" style="margin-bottom:0;">
          <div class="card-header">
            <div>
              <h3 class="card-title">${esc(t("campus_navigation", "Campus Navigation"))}</h3>
              <div style="font-size:0.8rem;color:var(--text-muted);">${esc(t("campus_nav_sub", "Click any pin to inspect, set Start/Destination, or view routes."))}</div>
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
              <span class="badge" style="background:#047857;color:#fff;">● Start</span>
              <span class="badge" style="background:var(--royal-600);color:#fff;">● Dest</span>
              <span class="badge badge-high">● Emergency</span>
              ${isAdmin ? `<button type="button" id="cn-pick-coords-btn" class="btn btn-outline btn-sm">Pick X/Y on Map</button>` : ""}
            </div>
          </div>
          <div id="campus-map-stage" class="campus-map-stage">
            <div class="campus-map-bg-grid"></div>
            ${cfg.map_image_url ? `<img src="${cfg.map_image_url}" alt="Campus Map" class="campus-map-img" />` : ""}
            <svg id="campus-map-svg" class="campus-map-svg" viewBox="0 0 100 100" preserveAspectRatio="none"></svg>
            <div id="campus-pins-layer"></div>
          </div>
          <div id="campus-selected-card" style="margin-top:14px;padding:12px 14px;background:var(--sky-50);border:1px solid var(--border-blue);border-radius:12px;"></div>
        </div>

        <div class="card" style="margin-bottom:0;">
          <h3 class="card-title" style="margin-bottom:12px;">${esc(t("directions_title", "Step-by-Step Directions"))}</h3>
          <div class="form-group">
            <label class="form-label">${esc(t("starting_point", "Starting Point"))}</label>
            <select id="cn-from" class="form-control">
              ${allLocations.map((l) => `<option value="${l.id}" ${l.id === startId ? "selected" : ""}>${esc(l.name)} (${esc(l.category)})</option>`).join("")}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">${esc(t("destination", "Destination"))}</label>
            <div style="display:flex;gap:8px;">
              <select id="cn-to" class="form-control">
                ${allLocations.map((l) => `<option value="${l.id}" ${l.id === destId ? "selected" : ""}>${esc(l.name)} (${esc(l.category)})</option>`).join("")}
              </select>
              <button type="button" id="cn-swap-btn" class="btn btn-outline btn-sm" title="Swap Start & Destination">⇄</button>
            </div>
          </div>
          <div class="form-group">
            <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-size:0.86rem;">
              <input type="checkbox" id="cn-accessible-only" />
              <span>${esc(t("accessible_route_only", "Shortest Accessible Route (Step-Free / Ramp / Lift)"))}</span>
            </label>
          </div>
          <button type="button" id="cn-find-route-btn" class="btn btn-primary btn-block">${esc(t("find_route", "Show Directions"))}</button>
          <div id="cn-route-output" style="margin-top:14px;"></div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Campus Locations Directory (${allLocations.length})</h3>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <input id="cn-dir-search" class="form-control" style="width:210px;" placeholder="Search blocks, labs, hostels..." />
            <select id="cn-dir-cat" class="lang-select">
              <option value="All">${esc(t("all_categories", "All Categories"))}</option>
              ${categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}
            </select>
            <label style="display:flex;align-items:center;gap:6px;font-size:0.84rem;cursor:pointer;">
              <input type="checkbox" id="cn-dir-acc" />
              <span>${esc(t("accessible_only", "Accessible Only"))}</span>
            </label>
          </div>
        </div>
        <div id="cn-dir-grid" class="campus-dir-grid"></div>
      </div>

      ${isAdmin ? `
      <div id="campus-admin-panel" class="card" style="border-color:var(--border-blue);">
        <div class="card-header">
          <h3 class="card-title">${esc(t("manage_campus_map", "Campus Map Manager"))} (Admin)</h3>
          <span class="badge badge-low">Real Campus Configuration</span>
        </div>

        <form id="cn-config-form" style="padding:14px;background:var(--sky-50);border-radius:12px;margin-bottom:18px;">
          <div class="form-row">
            <div class="form-group">
              <label class="form-label">Campus Map Title</label>
              <input id="cn-cfg-title" class="form-control" value="${esc(cfg.map_title || "")}" />
            </div>
            <div class="form-group">
              <label class="form-label">Map Data Mode</label>
              <select id="cn-cfg-mode" class="form-control">
                <option value="sample" ${cfg.map_mode === "sample" ? "selected" : ""}>Sample / Demo Data (Labelled)</option>
                <option value="verified" ${cfg.map_mode === "verified" ? "selected" : ""}>Verified Real College Campus Data</option>
              </select>
            </div>
          </div>
          <div class="form-row">
            <div class="form-group">
              <label class="form-label">External Map Service (Optional, uses GPS Lat/Lng)</label>
              <select id="cn-cfg-ext" class="form-control">
                <option value="" ${!cfg.external_map_provider ? "selected" : ""}>Disabled (Internal Map Only)</option>
                <option value="openstreetmap" ${cfg.external_map_provider === "openstreetmap" ? "selected" : ""}>OpenStreetMap</option>
                <option value="google_maps" ${cfg.external_map_provider === "google_maps" ? "selected" : ""}>Google Maps</option>
              </select>
            </div>
            <div class="form-group">
              <label class="form-label">Upload Real Campus Map Image (PNG, JPG, SVG)</label>
              <input id="cn-cfg-image" type="file" class="form-control" accept=".png,.jpg,.jpeg,.svg" />
            </div>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
            <button type="submit" class="btn btn-primary btn-sm">Save Map Configuration</button>
            <button type="button" id="cn-clear-sample-btn" class="btn btn-danger btn-sm">Clear Sample Locations &amp; Switch to Verified</button>
            ${cfg.has_custom_image ? `<button type="button" id="cn-remove-img-btn" class="btn btn-outline btn-sm">Remove Map Image</button>` : ""}
          </div>
        </form>

        <div class="charts-grid" style="margin-bottom:0;">
          <form id="cn-loc-form" style="padding:14px;border:1px solid var(--border);border-radius:12px;">
            <h4 id="cn-loc-form-title" style="margin-bottom:10px;color:var(--navy-900);">Add / Edit Campus Location</h4>
            <input type="hidden" id="cn-loc-id" value="" />
            <div class="form-row">
              <div class="form-group"><label class="form-label">Location Name</label><input id="cn-loc-name" class="form-control" required /></div>
              <div class="form-group"><label class="form-label">Category</label><select id="cn-loc-cat" class="form-control">${categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select></div>
            </div>
            <div class="form-row">
              <div class="form-group"><label class="form-label">Code</label><input id="cn-loc-code" class="form-control" placeholder="e.g., BLK-B" /></div>
              <div class="form-group"><label class="form-label">Building / Floor</label><input id="cn-loc-floor" class="form-control" placeholder="e.g., 2nd Floor" /></div>
            </div>
            <div class="form-row">
              <div class="form-group"><label class="form-label">Map X % (0-100)</label><input id="cn-loc-x" type="number" step="0.1" min="2" max="98" class="form-control" value="50" /></div>
              <div class="form-group"><label class="form-label">Map Y % (0-100)</label><input id="cn-loc-y" type="number" step="0.1" min="2" max="98" class="form-control" value="50" /></div>
            </div>
            <div class="form-row">
              <div class="form-group"><label class="form-label">Latitude (Optional GPS)</label><input id="cn-loc-lat" type="number" step="any" class="form-control" placeholder="e.g., 17.445" /></div>
              <div class="form-group"><label class="form-label">Longitude (Optional GPS)</label><input id="cn-loc-lng" type="number" step="any" class="form-control" placeholder="e.g., 78.348" /></div>
            </div>
            <div class="form-group"><label class="form-label">Description &amp; Contact</label><input id="cn-loc-desc" class="form-control" placeholder="Room details, hours, or desk info" /></div>
            <div style="display:flex;gap:14px;flex-wrap:wrap;margin-bottom:12px;font-size:0.84rem;">
              <label><input type="checkbox" id="cn-loc-acc" checked /> Accessible</label>
              <label><input type="checkbox" id="cn-loc-ramp" checked /> Ramp</label>
              <label><input type="checkbox" id="cn-loc-lift" /> Elevator</label>
            </div>
            <div style="display:flex;gap:8px;">
              <button type="submit" class="btn btn-primary btn-sm">Save Location</button>
              <button type="button" id="cn-loc-reset-btn" class="btn btn-outline btn-sm">Reset Form</button>
            </div>
          </form>

          <div style="padding:14px;border:1px solid var(--border);border-radius:12px;">
            <h4 style="margin-bottom:10px;color:var(--navy-900);">Manage Walking Paths &amp; Accessibility</h4>
            <form id="cn-path-form">
              <div class="form-row">
                <div class="form-group"><label class="form-label">From</label><select id="cn-path-from" class="form-control">${allLocations.map((l) => `<option value="${l.id}">${esc(l.name)}</option>`).join("")}</select></div>
                <div class="form-group"><label class="form-label">To</label><select id="cn-path-to" class="form-control">${allLocations.map((l) => `<option value="${l.id}">${esc(l.name)}</option>`).join("")}</select></div>
              </div>
              <div class="form-row">
                <div class="form-group"><label class="form-label">Distance (meters)</label><input id="cn-path-dist" type="number" min="1" step="1" class="form-control" value="60" required /></div>
                <div class="form-group"><label class="form-label">Path Note</label><input id="cn-path-note" class="form-control" placeholder="e.g., Covered ramp" /></div>
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
                <label style="font-size:0.84rem;"><input type="checkbox" id="cn-path-acc" checked /> Step-Free Accessible</label>
                <button type="submit" class="btn btn-secondary btn-sm">Add Path</button>
              </div>
            </form>
            <div style="max-height:190px;overflow-y:auto;border-top:1px solid var(--border);padding-top:8px;font-size:0.8rem;">
              ${allPaths.map((p) => `
                <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 0;border-bottom:1px solid #f1f5f9;gap:8px;">
                  <span>${esc(p.from_name)} ↔ ${esc(p.to_name)} (<strong>${p.distance_meters}m</strong>${p.is_accessible ? ", Accessible" : ", Stairs"})</span>
                  <button type="button" class="btn btn-outline btn-sm" style="padding:2px 7px;font-size:0.72rem;" data-del-path="${p.id}">✕</button>
                </div>`).join("") || `<div style="color:var(--text-muted);">No paths configured yet.</div>`}
            </div>
          </div>
        </div>
      </div>` : ""}
    `;

    function drawMap() {
      const svg = $("#campus-map-svg");
      const pinsLayer = $("#campus-pins-layer");
      const activePairs = new Set();
      if (activeRoute?.segments) {
        activeRoute.segments.forEach((s) => {
          activePairs.add(`${s.from_id}-${s.to_id}`);
          activePairs.add(`${s.to_id}-${s.from_id}`);
        });
      }

      let linesHtml = "";
      allPaths.forEach((p) => {
        const a = locById[p.from_location_id];
        const b = locById[p.to_location_id];
        if (!a || !b) return;
        const isActive = activePairs.has(`${a.id}-${b.id}`);
        if (!isActive) {
          linesHtml += `<line x1="${a.x_pct}" y1="${a.y_pct}" x2="${b.x_pct}" y2="${b.y_pct}" stroke="${p.is_accessible ? "#93c5fd" : "#cbd5e1"}" stroke-width="0.6" stroke-dasharray="${p.is_accessible ? "1.5 1.2" : "0.8 1.2"}" />`;
        }
      });

      if (activeRoute?.waypoints?.length >= 2) {
        const pts = activeRoute.waypoints.map((w) => `${w.x_pct},${w.y_pct}`).join(" ");
        linesHtml += `<polyline points="${pts}" fill="none" stroke="#2563eb" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />`;
      }
      svg.innerHTML = linesHtml;

      const curStart = Number($("#cn-from").value);
      const curDest = Number($("#cn-to").value);

      pinsLayer.innerHTML = allLocations
        .map((l) => {
          const classes = ["campus-pin"];
          if (l.id === curStart) classes.push("pin-start");
          else if (l.id === curDest) classes.push("pin-dest");
          else if (l.category === "Emergency Facility") classes.push("pin-emergency");
          if (l.id === selectedLocId) classes.push("pin-active");
          const label = l.code || l.name.slice(0, 12);
          return `<button type="button" class="${classes.join(" ")}" style="left:${l.x_pct}%;top:${l.y_pct}%;" data-pin-id="${l.id}" title="${esc(l.name)}">${esc(label)}</button>`;
        })
        .join("");

      pinsLayer.querySelectorAll("[data-pin-id]").forEach((btn) => {
        btn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          selectedLocId = Number(btn.getAttribute("data-pin-id"));
          renderSelectedLocation();
          drawMap();
        });
      });
    }

    function renderSelectedLocation() {
      const box = $("#campus-selected-card");
      const loc = locById[selectedLocId];
      if (!loc) {
        box.innerHTML = `<div style="color:var(--text-muted);font-size:0.86rem;">No locations configured yet.</div>`;
        return;
      }
      box.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap;">
          <div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:4px;">
              <span class="badge badge-low">${esc(loc.category)}</span>
              ${loc.is_accessible ? `<span class="badge badge-resolved">Step-Free Accessible</span>` : `<span class="badge badge-medium">Limited Access</span>`}
              ${loc.has_elevator ? `<span class="badge badge-submitted">Elevator</span>` : ""}
              ${loc.has_ramp ? `<span class="badge badge-submitted">Ramp</span>` : ""}
            </div>
            <strong style="color:var(--navy-900);font-size:0.98rem;">${esc(loc.name)}</strong>
            <div style="font-size:0.82rem;color:var(--text-muted);">${esc(loc.building_floor || "")} ${loc.contact_info ? "• " + esc(loc.contact_info) : ""}</div>
            ${loc.description ? `<div style="font-size:0.84rem;color:#334155;margin-top:4px;">${esc(loc.description)}</div>` : ""}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button type="button" class="btn btn-secondary btn-sm" id="cn-sel-start">${esc(t("set_as_start", "Set Start"))}</button>
            <button type="button" class="btn btn-primary btn-sm" id="cn-sel-dest">${esc(t("set_as_dest", "Set Destination"))}</button>
          </div>
        </div>`;

      $("#cn-sel-start").addEventListener("click", () => {
        $("#cn-from").value = String(loc.id);
        runRouteSearch();
      });
      $("#cn-sel-dest").addEventListener("click", () => {
        $("#cn-to").value = String(loc.id);
        runRouteSearch();
      });
    }

    async function runRouteSearch() {
      const fId = $("#cn-from").value;
      const tId = $("#cn-to").value;
      const acc = $("#cn-accessible-only").checked;
      const out = $("#cn-route-output");
      if (!fId || !tId) {
        out.innerHTML = `<div class="alert alert-info">Add campus locations to compute routes.</div>`;
        return;
      }
      try {
        const res = await api(`/api/campus/route?from_id=${fId}&to_id=${tId}&accessible_only=${acc}`);
        activeRoute = res;
        drawMap();
        const alt = res.alternatives || {};
        out.innerHTML = `
          <div style="padding:12px;border-radius:12px;background:var(--sky-50);border:1px solid var(--border-blue);margin-bottom:10px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <div>
                <div style="font-size:0.78rem;color:var(--text-muted);">${res.accessible_only ? "Accessible Step-Free Route" : "Shortest Route"}${res.is_sample_data ? " (Sample Data)" : ""}</div>
                <strong style="font-size:1.15rem;color:var(--navy-900);">${res.total_distance_meters} m • ~${res.estimated_walk_minutes} min walk</strong>
              </div>
              <span class="badge ${res.is_fully_accessible ? "badge-resolved" : "badge-medium"}">${res.is_fully_accessible ? "Step-Free" : "Includes Stairs"}</span>
            </div>
            ${alt.accessible_route_available && alt.shortest_distance_m !== alt.accessible_distance_m ? `
              <div style="font-size:0.78rem;color:#334155;margin-top:6px;">
                Shortest: <strong>${alt.shortest_distance_m}m</strong> • Accessible step-free: <strong>${alt.accessible_distance_m}m</strong>
              </div>` : ""}
            ${res.external_map_url ? `
              <div style="margin-top:8px;">
                <a class="btn btn-outline btn-sm" href="${esc(res.external_map_url)}" target="_blank" rel="noopener">${esc(t("open_external_map", "Open in External Maps"))} ↗</a>
              </div>` : ""}
          </div>
          <div style="display:flex;flex-direction:column;gap:7px;max-height:240px;overflow-y:auto;">
            ${(res.segments || []).map((s, idx) => `
              <div style="padding:8px 10px;border-left:3px solid ${s.is_accessible ? "var(--royal-600)" : "#f59e0b"};background:#f8fafc;border-radius:0 8px 8px 0;font-size:0.83rem;">
                <div><strong>${idx + 1}. ${esc(s.from_name)} → ${esc(s.to_name)}</strong> (${s.distance_meters}m)</div>
                <div style="color:var(--text-muted);font-size:0.77rem;">${esc(s.path_note)}</div>
              </div>`).join("") || `<div style="font-size:0.85rem;color:var(--text-muted);">Start and destination are the same location.</div>`}
          </div>`;
      } catch (err) {
        activeRoute = null;
        drawMap();
        out.innerHTML = `<div class="alert alert-warn">${esc(err.message)}</div>`;
      }
    }

    function renderDirectory() {
      const q = ($("#cn-dir-search").value || "").trim().toLowerCase();
      const cat = $("#cn-dir-cat").value;
      const accOnly = $("#cn-dir-acc").checked;
      const filtered = allLocations.filter((l) => {
        if (cat !== "All" && l.category !== cat) return false;
        if (accOnly && !l.is_accessible) return false;
        if (q && !`${l.name} ${l.code || ""} ${l.category} ${l.building_floor || ""} ${l.description || ""}`.toLowerCase().includes(q)) return false;
        return true;
      });
      const grid = $("#cn-dir-grid");
      if (!filtered.length) {
        grid.innerHTML = `<div style="color:var(--text-muted);padding:18px;">No matching campus locations found.</div>`;
        return;
      }
      grid.innerHTML = filtered
        .map(
          (l) => `
        <div class="card" style="margin:0;padding:14px;display:flex;flex-direction:column;justify-content:space-between;gap:10px;">
          <div>
            <div style="display:flex;justify-content:space-between;gap:6px;margin-bottom:6px;flex-wrap:wrap;">
              <span class="badge badge-low">${esc(l.category)}</span>
              ${l.is_accessible ? `<span class="badge badge-resolved">Accessible</span>` : `<span class="badge badge-medium">Stairs</span>`}
            </div>
            <div style="font-weight:700;color:var(--navy-900);">${esc(l.name)}</div>
            <div style="font-size:0.78rem;color:var(--text-muted);margin:2px 0 4px;">${esc(l.building_floor || "")}</div>
            <div style="font-size:0.82rem;color:#334155;">${esc(l.description || "")}</div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button type="button" class="btn btn-secondary btn-sm" data-dir-start="${l.id}">${esc(t("set_as_start", "Set Start"))}</button>
            <button type="button" class="btn btn-primary btn-sm" data-dir-dest="${l.id}">${esc(t("set_as_dest", "Set Destination"))}</button>
            ${isAdmin ? `<button type="button" class="btn btn-outline btn-sm" data-edit-loc="${l.id}">Edit</button><button type="button" class="btn btn-danger btn-sm" data-del-loc="${l.id}">✕</button>` : ""}
          </div>
        </div>`
        )
        .join("");

      grid.querySelectorAll("[data-dir-start]").forEach((b) => {
        b.addEventListener("click", () => {
          $("#cn-from").value = b.getAttribute("data-dir-start");
          selectedLocId = Number(b.getAttribute("data-dir-start"));
          renderSelectedLocation();
          runRouteSearch();
        });
      });
      grid.querySelectorAll("[data-dir-dest]").forEach((b) => {
        b.addEventListener("click", () => {
          $("#cn-to").value = b.getAttribute("data-dir-dest");
          selectedLocId = Number(b.getAttribute("data-dir-dest"));
          renderSelectedLocation();
          runRouteSearch();
        });
      });
      if (isAdmin) {
        grid.querySelectorAll("[data-edit-loc]").forEach((b) => {
          b.addEventListener("click", () => {
            const loc = locById[Number(b.getAttribute("data-edit-loc"))];
            if (!loc) return;
            $("#cn-loc-id").value = loc.id;
            $("#cn-loc-name").value = loc.name;
            $("#cn-loc-cat").value = loc.category;
            $("#cn-loc-code").value = loc.code || "";
            $("#cn-loc-floor").value = loc.building_floor || "";
            $("#cn-loc-x").value = loc.x_pct;
            $("#cn-loc-y").value = loc.y_pct;
            $("#cn-loc-lat").value = loc.latitude ?? "";
            $("#cn-loc-lng").value = loc.longitude ?? "";
            $("#cn-loc-desc").value = loc.description || "";
            $("#cn-loc-acc").checked = Boolean(loc.is_accessible);
            $("#cn-loc-ramp").checked = Boolean(loc.has_ramp);
            $("#cn-loc-lift").checked = Boolean(loc.has_elevator);
            $("#cn-loc-form-title").textContent = `Edit Location: ${loc.name}`;
            $("#cn-loc-form").scrollIntoView({ behavior: "smooth" });
          });
        });
        grid.querySelectorAll("[data-del-loc]").forEach((b) => {
          b.addEventListener("click", async () => {
            await api(`/api/campus/locations/${b.getAttribute("data-del-loc")}`, { method: "DELETE" });
            toast("Location deleted.", "success");
            renderCampusNavView(root);
          });
        });
      }
    }

    $("#cn-find-route-btn").addEventListener("click", runRouteSearch);
    $("#cn-accessible-only").addEventListener("change", runRouteSearch);
    $("#cn-swap-btn").addEventListener("click", () => {
      const prevF = $("#cn-from").value;
      $("#cn-from").value = $("#cn-to").value;
      $("#cn-to").value = prevF;
      runRouteSearch();
    });
    $("#cn-dir-search").addEventListener("input", renderDirectory);
    $("#cn-dir-cat").addEventListener("change", renderDirectory);
    $("#cn-dir-acc").addEventListener("change", renderDirectory);

    if (isAdmin) {
      $("#cn-pick-coords-btn").addEventListener("click", () => {
        pickCoordsMode = !pickCoordsMode;
        $("#cn-pick-coords-btn").textContent = pickCoordsMode ? "Click on Map Now..." : "Pick X/Y on Map";
      });
      $("#campus-map-stage").addEventListener("click", (ev) => {
        if (!pickCoordsMode) return;
        const rect = $("#campus-map-stage").getBoundingClientRect();
        const xp = Math.max(2, Math.min(98, ((ev.clientX - rect.left) / rect.width) * 100));
        const yp = Math.max(2, Math.min(98, ((ev.clientY - rect.top) / rect.height) * 100));
        $("#cn-loc-x").value = xp.toFixed(1);
        $("#cn-loc-y").value = yp.toFixed(1);
        pickCoordsMode = false;
        $("#cn-pick-coords-btn").textContent = "Pick X/Y on Map";
        toast(`Selected map coordinates: (${xp.toFixed(1)}%, ${yp.toFixed(1)}%)`, "info");
      });

      $("#cn-config-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          const fd = new FormData();
          fd.append("campus_map_title", $("#cn-cfg-title").value.trim());
          fd.append("campus_map_mode", $("#cn-cfg-mode").value);
          fd.append("external_map_provider", $("#cn-cfg-ext").value);
          if ($("#cn-cfg-image").files[0]) {
            fd.append("map_image", $("#cn-cfg-image").files[0]);
          }
          await api("/api/campus/map-config", { method: "POST", body: fd });
          toast("Campus map configuration saved.", "success");
          renderCampusNavView(root);
        } catch (err) {
          toast(err.message, "error");
        }
      });

      $("#cn-clear-sample-btn").addEventListener("click", async () => {
        await api("/api/campus/map-config", {
          method: "POST",
          body: JSON.stringify({ clear_sample_data: true, campus_map_mode: "verified" }),
        });
        toast("Sample campus data cleared.", "success");
        renderCampusNavView(root);
      });

      const remImgBtn = $("#cn-remove-img-btn");
      if (remImgBtn) {
        remImgBtn.addEventListener("click", async () => {
          const fd = new FormData();
          fd.append("remove_custom_image", "true");
          await api("/api/campus/map-config", { method: "POST", body: fd });
          toast("Custom map image removed.", "success");
          renderCampusNavView(root);
        });
      }

      $("#cn-loc-reset-btn").addEventListener("click", () => {
        $("#cn-loc-id").value = "";
        $("#cn-loc-form").reset();
        $("#cn-loc-form-title").textContent = "Add / Edit Campus Location";
      });

      $("#cn-loc-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          const editId = $("#cn-loc-id").value;
          const payload = {
            name: $("#cn-loc-name").value.trim(),
            category: $("#cn-loc-cat").value,
            code: $("#cn-loc-code").value.trim(),
            building_floor: $("#cn-loc-floor").value.trim(),
            x_pct: Number($("#cn-loc-x").value || 50),
            y_pct: Number($("#cn-loc-y").value || 50),
            latitude: $("#cn-loc-lat").value ? Number($("#cn-loc-lat").value) : null,
            longitude: $("#cn-loc-lng").value ? Number($("#cn-loc-lng").value) : null,
            description: $("#cn-loc-desc").value.trim(),
            is_accessible: $("#cn-loc-acc").checked,
            has_ramp: $("#cn-loc-ramp").checked,
            has_elevator: $("#cn-loc-lift").checked,
            is_sample: false,
          };
          if (editId) {
            await api(`/api/campus/locations/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
            toast("Location updated.", "success");
          } else {
            await api("/api/campus/locations", { method: "POST", body: JSON.stringify(payload) });
            toast("Location added.", "success");
          }
          renderCampusNavView(root);
        } catch (err) {
          toast(err.message, "error");
        }
      });

      $("#cn-path-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api("/api/campus/paths", {
            method: "POST",
            body: JSON.stringify({
              from_location_id: Number($("#cn-path-from").value),
              to_location_id: Number($("#cn-path-to").value),
              distance_meters: Number($("#cn-path-dist").value),
              path_note: $("#cn-path-note").value.trim(),
              is_accessible: $("#cn-path-acc").checked,
              is_sample: false,
            }),
          });
          toast("Campus path added.", "success");
          renderCampusNavView(root);
        } catch (err) {
          toast(err.message, "error");
        }
      });

      root.querySelectorAll("[data-del-path]").forEach((b) => {
        b.addEventListener("click", async () => {
          await api(`/api/campus/paths/${b.getAttribute("data-del-path")}`, { method: "DELETE" });
          toast("Path removed.", "success");
          renderCampusNavView(root);
        });
      });
    }

    drawMap();
    renderSelectedLocation();
    renderDirectory();
    if (allLocations.length >= 2) {
      await runRouteSearch();
    }
  }

  // ---------- Bootstrap ----------
  async function init() {
    setupAuthEvents();

    $("#mobile-menu-btn").addEventListener("click", () => {
      $("#sidebar").classList.toggle("open");
    });

    $("#topbar-notif-btn").addEventListener("click", () => navigate("notifications"));

    $("#global-search").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const q = e.target.value.trim();
        if (!q) return;
        if (state.user.role === "student") navigate("requests", q);
        else if (state.user.role === "staff") navigate("assigned", q);
        else navigate("triage", q);
      }
    });

    const handleLangSwitch = async (newLang) => {
      const draft = state.user ? captureDraftState() : null;
      state.lang = newLang;
      $("#auth-lang-select").value = newLang;
      $("#app-lang-select").value = newLang;
      applyStaticI18n();
      if (state.user) {
        state.user.preferred_language = newLang;
        renderSidebar();
        const item = getMenuItems().find((i) => i.id === state.view);
        if (item) $("#topbar-title").textContent = item.label;
        await renderCurrentView();
        restoreDraftState(draft);
        try {
          await api("/api/auth/profile", { method: "PUT", body: JSON.stringify({ preferred_language: newLang }) });
        } catch (_) {}
      }
    };

    $("#auth-lang-select").addEventListener("change", (e) => handleLangSwitch(e.target.value));
    $("#app-lang-select").addEventListener("change", (e) => handleLangSwitch(e.target.value));

    try {
      const [cfg, i18n, me] = await Promise.all([api("/api/config"), api("/api/i18n"), api("/api/auth/me")]);
      state.config = cfg;
      state.i18n = i18n;
      applyStaticI18n();

      if (me.authenticated && me.user) {
        enterApp(me.user, me.unread_notifications || 0);
      } else {
        const params = new URLSearchParams(window.location.search);
        const authErr = params.get("auth_error");
        if (authErr) {
          const msgMap = {
            account_not_provisioned: "Your Google account is not yet provisioned in EduMate. Contact your Campus Administrator.",
            oauth_token_failed: "Google sign-in could not be verified.",
            oauth_network_error: "Network error contacting Google OAuth.",
            missing_code: "Google sign-in was cancelled.",
          };
          showAuthAlert(msgMap[authErr] || "Authentication error.", "danger");
        }
      }
    } catch (err) {
      toast("Failed to initialize EduMate: " + err.message, "error");
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
