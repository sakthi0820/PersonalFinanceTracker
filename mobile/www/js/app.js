/* Personal Finance Manager — Offline-First Mobile App with Login Gate, Reports (PDF/XLSX/CSV) & Render Sync */

(function () {
  "use strict";

  const DB = window.PFMMobileDB;
  let state = {
    authenticated: false,
    username: "",
    serverUrl: "",
    token: "",
    tab: "home",
    period: "this_month",
    selectedTrackerId: null,
    searchQuery: "",
    txTypeFilter: "",
    reportType: "monthly",
    reportStart: "",
    reportEnd: "",
    reportTrackerId: "",
    categories: [],
    paymentMethods: [],
    trackers: [],
    transactions: [],
    budgets: [],
    attachments: [],
    pendingReceipts: [],
  };

  let cashflowChart = null;
  let trendChart = null;
  let catChart = null;

  async function boot() {
    await DB.open();
    const themeMeta = await DB.getOne("meta", "theme");
    document.documentElement.setAttribute("data-theme", themeMeta?.value || "dark");

    const srvMeta = await DB.getOne("meta", "server_url");
    const userMeta = await DB.getOne("meta", "auth_user");
    const tokenMeta = await DB.getOne("meta", "sync_token");
    const pinMeta = await DB.getOne("meta", "app_pin");
    state.serverUrl = srvMeta?.value || "";
    state.username = userMeta?.username || "";
    state.token = tokenMeta?.value || "";

    setupAuthGate(userMeta, pinMeta);
    bindGlobalEvents();
  }

  function setupAuthGate(userMeta, pinMeta = null) {
    const authScreen = document.getElementById("auth-screen");
    const heading = document.getElementById("auth-heading");
    const sub = document.getElementById("auth-sub");
    const btn = document.getElementById("auth-submit-btn");
    const errEl = document.getElementById("auth-error");
    const form = document.getElementById("mobile-login-form");
    const pinWrap = document.getElementById("pin-quick-wrap");
    const pinForm = document.getElementById("pin-quick-form");
    const pinErr = document.getElementById("pin-quick-err");

    if (state.username) form.elements.username.value = state.username;

    if (!userMeta) {
      heading.textContent = "Create offline account";
      sub.textContent = "Set a username and password to protect your on-device ledger.";
      btn.textContent = "Create & open app";
    } else {
      heading.textContent = "Sign in";
      sub.textContent = "Enter your credentials to unlock your private on-device ledger.";
      btn.textContent = "Sign in";
    }

    if (pinWrap && pinMeta?.value && userMeta) {
      pinWrap.style.display = "block";
      pinForm.onsubmit = async (e) => {
        e.preventDefault();
        pinErr.textContent = "";
        const val = document.getElementById("pin-quick-input").value.trim();
        if (val !== pinMeta.value) {
          pinErr.textContent = "Incorrect PIN.";
          return;
        }
        document.getElementById("pin-quick-input").value = "";
        state.username = userMeta.username;
        state.authenticated = true;
        authScreen.classList.remove("open");
        await refreshState();
        updateHeaderStatus();
        render();
      };
    } else if (pinWrap) {
      pinWrap.style.display = "none";
    }

    authScreen.classList.add("open");

    form.onsubmit = async (e) => {
      e.preventDefault();
      errEl.textContent = "";
      const username = form.elements.username.value.trim();
      const password = form.elements.password.value;

      if (!username || password.length < 4) {
        errEl.textContent = "Enter a valid username and password (min 4 characters).";
        return;
      }

      btn.disabled = true;
      btn.textContent = "Signing in...";

      try {
        const passHash = await DB.sha256(`${username}:${password}`);
        const existingAuth = await DB.getOne("meta", "auth_user");
        if (!existingAuth) {
          await DB.put("meta", { key: "auth_user", username, passHash });
        } else {
          if (existingAuth.username !== username || existingAuth.passHash !== passHash) {
            throw new Error("Invalid username or password.");
          }
        }

        state.username = username;
        state.authenticated = true;
        form.elements.password.value = "";
        authScreen.classList.remove("open");

        await refreshState();
        updateHeaderStatus();
        render();
      } catch (err) {
        errEl.textContent = err.message || "Unable to sign in.";
      } finally {
        btn.disabled = false;
        const latestAuth = await DB.getOne("meta", "auth_user");
        btn.textContent = latestAuth ? "Sign in" : "Create & open app";
      }
    };
  }

  function updateHeaderStatus() {
    const el = document.getElementById("header-sub-status");
    const badge = document.getElementById("sync-status-badge");
    if (state.serverUrl && state.token) {
      el.textContent = `@${state.username} • Synced`;
      if (badge) { badge.className = "badge badge-in"; badge.textContent = "Connected"; }
    } else {
      el.textContent = `@${state.username} • On-Device`;
      if (badge) { badge.className = "badge badge-neutral"; badge.textContent = "Local Only"; }
    }
  }

  async function refreshState() {
    state.categories = await DB.getAll("categories");
    state.paymentMethods = await DB.getAll("payment_methods");
    state.trackers = await DB.getAll("trackers");
    state.transactions = (await DB.getAll("transactions")).sort((a, b) =>
      b.txDate.localeCompare(a.txDate) || b.id - a.id
    );
    state.budgets = await DB.getAll("budgets");
    state.attachments = await DB.getAll("attachments");
  }

  function showToast(msg) {
    const old = document.querySelector(".toast");
    if (old) old.remove();
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  function normalizeServerUrl(rawInput) {
    let raw = String(rawInput || "").trim();
    if (!raw) return "";
    if (!/^https?:\/\//i.test(raw)) raw = "https://" + raw;
    try {
      return new URL(raw).origin;
    } catch (e) {
      return raw.replace(/\/+$/, "");
    }
  }

  async function performRenderSync(silent = false) {
    const url = normalizeServerUrl(document.getElementById("sync-url-input")?.value || state.serverUrl);
    const syncUser = (document.getElementById("sync-user-input")?.value || state.username || "").trim();
    const syncPass = document.getElementById("sync-pass-input")?.value || "";
    const syncBtn = document.getElementById("sync-now-btn");
    if (!url) {
      if (!silent) showToast("Enter your Render URL first.");
      return;
    }
    state.serverUrl = url;
    await DB.put("meta", { key: "server_url", value: url });
    if (document.getElementById("sync-url-input")) {
      document.getElementById("sync-url-input").value = url;
    }
    if (syncBtn) {
      syncBtn.disabled = true;
      syncBtn.textContent = "Connecting to Render...";
    }
    try {
      if (!state.token || (syncUser && syncPass)) {
        if (!syncUser || !syncPass) {
          throw new Error("Enter your Render username & password once to authorize sync.");
        }
        if (syncBtn) syncBtn.textContent = "Signing in to Render...";
        const loginRes = await fetch(`${url}/api/mobile/login`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username: syncUser, password: syncPass }),
        });
        const loginText = await loginRes.text();
        let loginData = {};
        try { loginData = JSON.parse(loginText); } catch (e) {}
        if (!loginRes.ok) throw new Error(loginData.error || `Render login failed (HTTP ${loginRes.status}).`);
        state.token = loginData.token;
        await DB.put("meta", { key: "sync_token", value: state.token });
        const passEl = document.getElementById("sync-pass-input");
        if (passEl) passEl.value = "";
      }
      if (syncBtn) syncBtn.textContent = "Syncing records...";
      const catMap = new Map(state.categories.map((c) => [c.id, c]));
      const pmMap = new Map(state.paymentMethods.map((p) => [p.id, p]));
      const payload = {
        categories: state.categories,
        trackers: state.trackers,
        transactions: state.transactions.map((t) => ({
          ...t,
          code: t.code || DB.genTxCode(t.txDate),
          categoryName: catMap.get(t.categoryId)?.name || "Other",
          paymentMethodCode: pmMap.get(t.paymentMethodId)?.code || "other",
          paymentMethodName: pmMap.get(t.paymentMethodId)?.name || "Other",
        })),
        budgets: state.budgets,
      };

      const res = await fetch(`${url}/api/mobile/sync`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${state.token}`,
        },
        body: JSON.stringify(payload),
      });
      const resText = await res.text();
      let data = {};
      try { data = JSON.parse(resText); } catch (e) {}
      if (res.status === 401) {
        state.token = "";
        await DB.put("meta", { key: "sync_token", value: "" });
        throw new Error("Session expired. Enter your Render password and tap Sync again.");
      }
      if (!res.ok) throw new Error(data.error || `Sync failed (HTTP ${res.status}).`);

      state.serverUrl = url;
      await DB.put("meta", { key: "server_url", value: url });
      const pulled = await DB.applyServerSnapshot(data);
      const syncStamp = new Date().toLocaleTimeString();
      await DB.put("meta", { key: "last_sync", value: syncStamp });
      await refreshState();
      updateHeaderStatus();
      const info = document.getElementById("sync-last-info");
      if (info) info.textContent = `Last synced at ${syncStamp} · Pushed ${data.pushed_transactions}, Pulled ${pulled}`;
      if (!silent) showToast(`Synced (+${data.pushed_transactions} sent, +${pulled} pulled).`);
      render();
    } catch (err) {
      if (!silent) showToast(err.message || "Could not reach Render server (check internet or URL).");
    } finally {
      if (syncBtn) {
        syncBtn.disabled = false;
        syncBtn.textContent = "Sync Now with Render";
      }
    }
  }

  function getPeriodRange(period) {
    const today = DB.todayIST();
    const [y, m, d] = today.split("-").map(Number);
    if (period === "today") return [today, today, "Today"];
    if (period === "week") {
      const dt = new Date(y, m - 1, d);
      const s = new Date(dt);
      s.setDate(dt.getDate() - ((dt.getDay() + 6) % 7));
      return [s.toISOString().slice(0, 10), today, "This Week"];
    }
    if (period === "this_month") return [`${today.slice(0, 7)}-01`, today, "This Month"];
    if (period === "prev_month") {
      const prev = new Date(y, m - 2, 1);
      const end = new Date(y, m - 1, 0);
      return [prev.toISOString().slice(0, 10), end.toISOString().slice(0, 10), "Prev Month"];
    }
    if (period === "year") return [`${y}-01-01`, `${y}-12-31`, `Year ${y}`];
    return [null, null, "All Time"];
  }

  function catName(id) { return state.categories.find((c) => c.id === id)?.name || "Other"; }
  function catColor(id) { return state.categories.find((c) => c.id === id)?.color || "#64748b"; }
  function pmName(id) { return state.paymentMethods.find((p) => p.id === id)?.name || "Other"; }
  function trkName(id) { return state.trackers.find((t) => t.id === id)?.name || ""; }

  function render() {
    if (!state.authenticated) return;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === state.tab);
    });
    const root = document.getElementById("app-view");
    if (state.tab === "home") renderHome(root);
    else if (state.tab === "ledger") renderLedger(root);
    else if (state.tab === "trackers") renderTrackers(root);
    else if (state.tab === "reports") renderReports(root);
  }

  function renderHome(root) {
    const [startD, endD, label] = getPeriodRange(state.period);
    const filtered = state.transactions.filter((t) => {
      if (startD && t.txDate < startD) return false;
      if (endD && t.txDate > endD) return false;
      return true;
    });

    const inc = filtered.filter((t) => t.txType === "income").reduce((a, b) => a + b.amountPaise, 0);
    const exp = filtered.filter((t) => t.txType === "expense").reduce((a, b) => a + b.amountPaise, 0);
    const allInc = state.transactions.filter((t) => t.txType === "income").reduce((a, b) => a + b.amountPaise, 0);
    const allExp = state.transactions.filter((t) => t.txType === "expense").reduce((a, b) => a + b.amountPaise, 0);
    const netAll = allInc - allExp;
    const savRate = inc > 0 ? Math.round(((inc - exp) / inc) * 1000) / 10 : 0;

    const catAgg = {};
    filtered.filter((t) => t.txType === "expense").forEach((t) => {
      catAgg[t.categoryId] = (catAgg[t.categoryId] || 0) + t.amountPaise;
    });
    const topCats = Object.entries(catAgg)
      .map(([cid, amt]) => ({ id: Number(cid), name: catName(Number(cid)), color: catColor(Number(cid)), amt }))
      .sort((a, b) => b.amt - a.amt)
      .slice(0, 5);

    root.innerHTML = `
      <div class="seg-row">
        ${[["today","Today"],["week","Week"],["this_month","Month"],["prev_month","Prev"],["year","Year"],["all","All"]].map(([k, lbl]) =>
          `<button class="seg-btn ${state.period === k ? "active" : ""}" data-period="${k}">${lbl}</button>`
        ).join("")}
      </div>

      <div class="balance-hero">
        <div class="hero-label">Net Worth · On-Device Ledger (${label})</div>
        <div class="hero-value num ${netAll >= 0 ? "text-success" : "text-danger"}">${DB.formatINR(netAll)}</div>
        <div class="hero-grid">
          <div class="hero-stat"><span>Income</span><strong class="num text-success">${DB.formatINR(inc)}</strong></div>
          <div class="hero-stat"><span>Expenses</span><strong class="num text-danger">${DB.formatINR(exp)}</strong></div>
          <div class="hero-stat"><span>Savings Rate</span><strong class="num">${savRate}%</strong></div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h3>Cashflow Overview</h3>
          <span class="badge badge-neutral">${filtered.length} txns</span>
        </div>
        <div style="height:185px;position:relative;"><canvas id="m-cashflow-chart"></canvas></div>
      </div>

      <div class="card">
        <div class="card-head">
          <h3>Expense Trajectory (6 Months)</h3>
          <span class="text-muted" style="font-size:11.5px;">INR</span>
        </div>
        <div style="height:170px;position:relative;"><canvas id="m-trend-chart"></canvas></div>
      </div>

      <div class="card">
        <div class="card-head">
          <h3>Top Categories</h3>
          <span class="text-muted" style="font-size:11.5px;">${label}</span>
        </div>
        ${topCats.length ? `
          <div style="display:grid;grid-template-columns:120px 1fr;gap:14px;align-items:center;">
            <div style="height:120px;"><canvas id="m-cat-chart"></canvas></div>
            <div>
              ${topCats.map((c) => `
                <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:6px;">
                  <span><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${c.color};margin-right:6px;"></span>${c.name}</span>
                  <strong class="num">${DB.formatINR(c.amt)}</strong>
                </div>
              `).join("")}
            </div>
          </div>
        ` : `<p class="text-muted" style="margin:6px 0;font-size:13px;">No expenses recorded for ${label}. Tap + below to add one.</p>`}
      </div>

      <div class="card">
        <div class="card-head">
          <h3>Active Trackers &amp; Trips</h3>
          <button class="btn btn-secondary btn-sm" id="home-to-trackers">Manage</button>
        </div>
        ${state.trackers.slice(0, 3).map((trk) => {
          const txs = state.transactions.filter((t) => t.trackerId === trk.id);
          const spent = txs.filter((t) => t.txType === "expense").reduce((a, b) => a + b.amountPaise, 0);
          const bud = trk.plannedBudgetPaise || 0;
          const pct = bud > 0 ? Math.round((spent / bud) * 1000) / 10 : 0;
          return `
            <div style="padding:9px 0;border-bottom:1px solid var(--border);">
              <div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:5px;">
                <strong>${escapeHtml(trk.name)}</strong>
                <strong class="num">${DB.formatINR(spent)}</strong>
              </div>
              ${bud > 0 ? `<div class="progress-track"><div class="progress-fill ${pct > 100 ? "over" : pct >= 75 ? "warn" : ""}" style="width:${Math.min(pct, 100)}%"></div></div>` : ""}
            </div>
          `;
        }).join("") || `<p class="text-muted" style="margin:4px 0;font-size:12.5px;">No trackers yet.</p>`}
      </div>

      <div class="card">
        <div class="card-head">
          <h3>Recent Activity</h3>
          <button class="btn btn-secondary btn-sm" id="home-to-ledger">View All</button>
        </div>
        ${filtered.slice(0, 6).map(renderTxRow).join("") || `<p class="text-muted" style="margin:4px 0;">No transactions yet.</p>`}
      </div>
    `;

    root.querySelectorAll("[data-period]").forEach((btn) => {
      btn.onclick = () => { state.period = btn.dataset.period; render(); };
    });
    document.getElementById("home-to-ledger").onclick = () => { state.tab = "ledger"; render(); };
    document.getElementById("home-to-trackers").onclick = () => { state.tab = "trackers"; render(); };
    bindTxRowClicks(root);
    renderHomeCharts(inc, exp, topCats);
  }

  function renderHomeCharts(inc, exp, topCats) {
    if (typeof Chart === "undefined") return;
    if (cashflowChart) cashflowChart.destroy();
    if (trendChart) trendChart.destroy();
    if (catChart) catChart.destroy();

    const isDark = document.documentElement.getAttribute("data-theme") !== "light";
    const textColor = isDark ? "#9ca3af" : "#4b5563";
    const gridColor = isDark ? "rgba(255,255,255,0.06)" : "rgba(17,24,39,0.06)";

    const cfCtx = document.getElementById("m-cashflow-chart");
    if (cfCtx) {
      cashflowChart = new Chart(cfCtx, {
        type: "bar",
        data: {
          labels: ["Income", "Expenses", "Net"],
          datasets: [{
            data: [inc / 100, exp / 100, Math.max(0, (inc - exp) / 100)],
            backgroundColor: ["#059669", "#dc2626", "#0284c7"],
            borderRadius: 6,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: textColor }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { color: textColor, callback: (v) => "₹" + Number(v).toLocaleString("en-IN") }, grid: { color: gridColor } },
          },
        },
      });
    }

    const trCtx = document.getElementById("m-trend-chart");
    if (trCtx) {
      const today = DB.todayIST();
      const [cy, cm] = today.split("-").map(Number);
      const months = [];
      for (let i = 5; i >= 0; i--) {
        const d = new Date(cy, cm - 1 - i, 1);
        const ym = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
        const label = d.toLocaleString("en-US", { month: "short" });
        const sumExp = state.transactions.filter((t) => t.txType === "expense" && t.txDate.startsWith(ym)).reduce((a, b) => a + b.amountPaise, 0);
        months.push({ label, val: sumExp / 100 });
      }
      trendChart = new Chart(trCtx, {
        type: "line",
        data: {
          labels: months.map((m) => m.label),
          datasets: [{ label: "Expenses", data: months.map((m) => m.val), borderColor: "#10b981", backgroundColor: "rgba(16, 185, 129, 0.14)", borderWidth: 2, fill: true, tension: 0.32 }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: textColor }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { color: textColor, callback: (v) => "₹" + Number(v).toLocaleString("en-IN") }, grid: { color: gridColor } },
          },
        },
      });
    }

    const cCtx = document.getElementById("m-cat-chart");
    if (cCtx && topCats.length) {
      catChart = new Chart(cCtx, {
        type: "doughnut",
        data: { labels: topCats.map((c) => c.name), datasets: [{ data: topCats.map((c) => c.amt / 100), backgroundColor: topCats.map((c) => c.color), borderWidth: 0 }] },
        options: { responsive: true, maintainAspectRatio: false, cutout: "68%", plugins: { legend: { display: false } } },
      });
    }
  }

  function renderTxRow(t) {
    const attCount = state.attachments.filter((a) => a.transactionId === t.id).length;
    const tName = t.trackerId ? trkName(t.trackerId) : "";
    const mono = (t.merchant || t.description || "TX").slice(0, 2);
    return `
      <div class="tx-row" data-tx-id="${t.id}">
        <div class="tx-left">
          <div class="monogram">${escapeHtml(mono)}</div>
          <div class="tx-meta">
            <strong>${escapeHtml(t.description)}</strong>
            <span>${DB.formatDDMMYYYY(t.txDate)} · ${escapeHtml(catName(t.categoryId))} · ${escapeHtml(pmName(t.paymentMethodId))}${tName ? " · " + escapeHtml(tName) : ""}${attCount ? " · " + attCount + " file" : ""}</span>
          </div>
        </div>
        <div class="tx-right">
          <strong class="num ${t.txType === "income" ? "text-success" : "text-danger"}">${t.txType === "income" ? "+" : "-"}${DB.formatINR(t.amountPaise)}</strong>
          <span>${t.txType === "income" ? "Inflow" : "Outflow"}</span>
        </div>
      </div>
    `;
  }

  function renderLedger(root) {
    const q = state.searchQuery.toLowerCase();
    const list = state.transactions.filter((t) => {
      if (state.txTypeFilter && t.txType !== state.txTypeFilter) return false;
      if (q) {
        const hay = `${t.description} ${t.merchant || ""} ${catName(t.categoryId)} ${trkName(t.trackerId)}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    root.innerHTML = `
      <div class="card">
        <div style="display:flex;gap:8px;margin-bottom:10px;">
          <input id="ledger-search" type="search" class="form-control" placeholder="Search merchant, category, tracker..." value="${escapeHtml(state.searchQuery)}">
        </div>
        <div class="seg-row" style="margin-bottom:0;">
          <button class="seg-btn ${state.txTypeFilter === "" ? "active" : ""}" data-tf="">All (${state.transactions.length})</button>
          <button class="seg-btn ${state.txTypeFilter === "expense" ? "active" : ""}" data-tf="expense">Expenses</button>
          <button class="seg-btn ${state.txTypeFilter === "income" ? "active" : ""}" data-tf="income">Income</button>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h3>Transactions (${list.length})</h3>
          <button class="btn btn-primary btn-sm" id="ledger-add-btn">+ New</button>
        </div>
        ${list.map(renderTxRow).join("") || `<p class="text-muted">No matching transactions stored on device.</p>`}
      </div>
    `;

    document.getElementById("ledger-search").oninput = (e) => {
      state.searchQuery = e.target.value;
      renderLedger(root);
      const inp = document.getElementById("ledger-search");
      inp.focus();
      inp.setSelectionRange(inp.value.length, inp.value.length);
    };
    root.querySelectorAll("[data-tf]").forEach((b) => {
      b.onclick = () => { state.txTypeFilter = b.dataset.tf; renderLedger(root); };
    });
    document.getElementById("ledger-add-btn").onclick = () => openTxModal();
    bindTxRowClicks(root);
  }

  function renderTrackers(root) {
    if (state.selectedTrackerId) {
      const trk = state.trackers.find((t) => t.id === state.selectedTrackerId);
      if (trk) {
        const txs = state.transactions.filter((t) => t.trackerId === trk.id);
        const spent = txs.filter((t) => t.txType === "expense").reduce((a, b) => a + b.amountPaise, 0);
        const bud = trk.plannedBudgetPaise || 0;
        const pct = bud > 0 ? Math.round((spent / bud) * 1000) / 10 : 0;

        root.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <button class="btn btn-secondary btn-sm" id="back-to-trackers">&larr; All Trackers</button>
            <button class="btn btn-danger btn-sm" id="del-tracker-btn">Delete (Keep Ledger)</button>
          </div>

          <div class="balance-hero" style="border-top:3px solid ${trk.color || "#059669"};">
            <div class="hero-label">${escapeHtml(trk.trackerType.toUpperCase())}${trk.destination ? " · " + escapeHtml(trk.destination) : ""}</div>
            <div style="font-size:20px;font-weight:700;margin:4px 0 8px;">${escapeHtml(trk.name)}</div>
            <div class="hero-grid">
              <div class="hero-stat"><span>Spent</span><strong class="num text-danger">${DB.formatINR(spent)}</strong></div>
              <div class="hero-stat"><span>Budget</span><strong class="num">${bud > 0 ? DB.formatINR(bud) : "—"}</strong></div>
              <div class="hero-stat"><span>Remaining</span><strong class="num ${spent > bud && bud > 0 ? "text-danger" : "text-success"}">${bud > 0 ? DB.formatINR(bud - spent) : "—"}</strong></div>
            </div>
            ${bud > 0 ? `<div class="progress-track" style="margin-top:12px;"><div class="progress-fill ${pct > 100 ? "over" : pct >= 75 ? "warn" : ""}" style="width:${Math.min(pct, 100)}%"></div></div>` : ""}
          </div>

          <div class="card">
            <div class="card-head">
              <h3>Tracker Transactions (${txs.length})</h3>
              <button class="btn btn-primary btn-sm" id="trk-add-tx">+ Log Expense</button>
            </div>
            ${txs.map(renderTxRow).join("") || `<p class="text-muted">No expenses assigned yet.</p>`}
          </div>
        `;
        document.getElementById("back-to-trackers").onclick = () => { state.selectedTrackerId = null; renderTrackers(root); };
        document.getElementById("trk-add-tx").onclick = () => openTxModal(null, trk.id);
        document.getElementById("del-tracker-btn").onclick = async () => {
          for (const t of txs) { t.trackerId = null; await DB.put("transactions", t); }
          await DB.del("trackers", trk.id);
          state.selectedTrackerId = null;
          await refreshState();
          showToast("Tracker removed. All transactions preserved.");
          render();
        };
        bindTxRowClicks(root);
        return;
      }
    }

    root.innerHTML = `
      <div class="card">
        <div class="card-head">
          <h3>Trackers &amp; Trips (${state.trackers.length})</h3>
          <button class="btn btn-primary btn-sm" id="new-tracker-btn">+ New Tracker</button>
        </div>
        <p class="text-muted" style="font-size:12px;margin:0;">Each transaction belongs to at most one tracker—never double-counted.</p>
      </div>

      ${state.trackers.map((trk) => {
        const txs = state.transactions.filter((t) => t.trackerId === trk.id);
        const spent = txs.filter((t) => t.txType === "expense").reduce((a, b) => a + b.amountPaise, 0);
        const bud = trk.plannedBudgetPaise || 0;
        const pct = bud > 0 ? Math.round((spent / bud) * 1000) / 10 : 0;
        return `
          <div class="card" data-open-trk="${trk.id}" style="cursor:pointer;border-left:4px solid ${trk.color || "#059669"};">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <strong>${escapeHtml(trk.name)}</strong>
              <span class="badge badge-neutral">${escapeHtml(trk.trackerType)}</span>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:8px;">
              <span class="text-muted">${txs.length} txn(s)${trk.destination ? " · " + escapeHtml(trk.destination) : ""}</span>
              <strong class="num">${DB.formatINR(spent)}${bud > 0 ? " / " + DB.formatINR(bud) : ""}</strong>
            </div>
            ${bud > 0 ? `<div class="progress-track"><div class="progress-fill ${pct > 100 ? "over" : pct >= 75 ? "warn" : ""}" style="width:${Math.min(pct, 100)}%"></div></div>` : ""}
          </div>
        `;
      }).join("") || `<div class="card"><p class="text-muted">No trackers yet. Create one for Trips, Events, Shopping, or Projects.</p></div>`}
    `;

    document.getElementById("new-tracker-btn").onclick = openTrackerModal;
    root.querySelectorAll("[data-open-trk]").forEach((el) => {
      el.onclick = () => { state.selectedTrackerId = Number(el.dataset.openTrk); renderTrackers(root); };
    });
  }

  function buildMobileReportPayload() {
    let txs = state.transactions.filter((t) => {
      if (state.reportStart && t.txDate < state.reportStart) return false;
      if (state.reportEnd && t.txDate > state.reportEnd) return false;
      if (state.reportTrackerId && String(t.trackerId || "") !== String(state.reportTrackerId)) return false;
      if (state.reportType === "income" && t.txType !== "income") return false;
      if (["expense", "daily", "weekly"].includes(state.reportType) && t.txType !== "expense") return false;
      if (state.reportType === "trip") {
        const trk = state.trackers.find((x) => x.id === t.trackerId);
        if (!trk || trk.trackerType !== "trip") return false;
      }
      return true;
    });

    const inc = txs.filter((t) => t.txType === "income").reduce((a, b) => a + b.amountPaise, 0);
    const exp = txs.filter((t) => t.txType === "expense").reduce((a, b) => a + b.amountPaise, 0);
    const net = inc - exp;
    const savPct = inc > 0 ? Math.round((net / inc) * 1000) / 10 : 0;

    // Group breakdown
    const groups = new Map();
    for (const t of txs) {
      let key = catName(t.categoryId);
      if (state.reportType === "payment_method") key = pmName(t.paymentMethodId);
      else if (state.reportType === "tracker" || state.reportType === "trip") key = t.trackerId ? trkName(t.trackerId) : "Unassigned";
      else if (state.reportType === "daily") key = DB.formatDDMMYYYY(t.txDate);
      else if (state.reportType === "monthly" || state.reportType === "savings") key = t.txDate.slice(0, 7);

      const cur = groups.get(key) || { label: key, inc: 0, exp: 0, count: 0 };
      if (t.txType === "income") cur.inc += t.amountPaise;
      else cur.exp += t.amountPaise;
      cur.count++;
      groups.set(key, cur);
    }

    const titleMap = {
      monthly: "Monthly Financial Report",
      daily: "Daily Expense Report",
      weekly: "Weekly Expense Report",
      income: "Income Report",
      expense: "Expense Report",
      category: "Category-wise Report",
      payment_method: "Payment Method Report",
      tracker: "Tracker-wise Report",
      trip: "Trip-specific Report",
      savings: "Savings Analysis Report",
    };

    return {
      title: titleMap[state.reportType] || "Financial Report",
      txs,
      inc,
      exp,
      net,
      savPct,
      breakdown: Array.from(groups.values()).sort((a, b) => (b.exp + b.inc) - (a.exp + a.inc)),
    };
  }

  function renderReports(root) {
    const p = buildMobileReportPayload();
    root.innerHTML = `
      <div class="card">
        <div class="card-head">
          <h3>Reports &amp; Export Center</h3>
          <span class="badge badge-neutral">${p.txs.length} txns</span>
        </div>
        <div class="form-grid" style="margin-bottom:12px;">
          <div class="form-group full">
            <label class="form-label">Report Type</label>
            <select id="rep-type-sel" class="form-control">
              <option value="monthly" ${state.reportType === "monthly" ? "selected" : ""}>Monthly Financial Report</option>
              <option value="daily" ${state.reportType === "daily" ? "selected" : ""}>Daily Expense Report</option>
              <option value="income" ${state.reportType === "income" ? "selected" : ""}>Income Report</option>
              <option value="expense" ${state.reportType === "expense" ? "selected" : ""}>Expense Report</option>
              <option value="category" ${state.reportType === "category" ? "selected" : ""}>Category-wise Report</option>
              <option value="payment_method" ${state.reportType === "payment_method" ? "selected" : ""}>Payment Method Report</option>
              <option value="tracker" ${state.reportType === "tracker" ? "selected" : ""}>Tracker-wise Report</option>
              <option value="trip" ${state.reportType === "trip" ? "selected" : ""}>Trip-specific Report</option>
              <option value="savings" ${state.reportType === "savings" ? "selected" : ""}>Savings Analysis Report</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">From Date</label>
            <input id="rep-start" type="date" class="form-control" value="${state.reportStart}">
          </div>
          <div class="form-group">
            <label class="form-label">To Date</label>
            <input id="rep-end" type="date" class="form-control" value="${state.reportEnd}">
          </div>
          <div class="form-group full">
            <label class="form-label">Filter Tracker / Trip</label>
            <select id="rep-tracker" class="form-control">
              <option value="">All / Entire Ledger</option>
              ${state.trackers.map((t) => `<option value="${t.id}" ${String(t.id) === String(state.reportTrackerId) ? "selected" : ""}>${escapeHtml(t.name)}</option>`).join("")}
            </select>
          </div>
        </div>

        <div class="export-grid">
          <button id="rep-export-pdf" type="button" class="btn btn-danger btn-sm">PDF</button>
          <button id="rep-export-xlsx" type="button" class="btn btn-primary btn-sm">Excel (.xlsx)</button>
          <button id="rep-export-csv" type="button" class="btn btn-secondary btn-sm">CSV</button>
        </div>
      </div>

      <div class="balance-hero">
        <div class="hero-label">${escapeHtml(p.title)}</div>
        <div class="hero-value num ${p.net >= 0 ? "text-success" : "text-danger"}">${DB.formatINR(p.net)}</div>
        <div class="hero-grid">
          <div class="hero-stat"><span>Income</span><strong class="num text-success">${DB.formatINR(p.inc)}</strong></div>
          <div class="hero-stat"><span>Expenses</span><strong class="num text-danger">${DB.formatINR(p.exp)}</strong></div>
          <div class="hero-stat"><span>Savings</span><strong class="num">${p.savPct}%</strong></div>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><h3>Breakdown</h3></div>
        ${p.breakdown.map((b) => `
          <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--border);font-size:13px;">
            <span><strong>${escapeHtml(b.label)}</strong> <span class="text-muted">(${b.count})</span></span>
            <span class="num">${b.exp > 0 ? DB.formatINR(b.exp) : DB.formatINR(b.inc)}</span>
          </div>
        `).join("") || `<p class="text-muted">No matching records for this report.</p>`}
      </div>
    `;

    document.getElementById("rep-type-sel").onchange = (e) => { state.reportType = e.target.value; renderReports(root); };
    document.getElementById("rep-start").onchange = (e) => { state.reportStart = e.target.value; renderReports(root); };
    document.getElementById("rep-end").onchange = (e) => { state.reportEnd = e.target.value; renderReports(root); };
    document.getElementById("rep-tracker").onchange = (e) => { state.reportTrackerId = e.target.value; renderReports(root); };
    document.getElementById("rep-export-pdf").onclick = () => exportMobilePDF(p);
    document.getElementById("rep-export-xlsx").onclick = () => exportMobileExcel(p);
    document.getElementById("rep-export-csv").onclick = () => exportMobileCSV(p);
  }

  function exportMobilePDF(p) {
    if (!window.jspdf || !window.jspdf.jsPDF) {
      showToast("PDF library not loaded.");
      return;
    }
    const { jsPDF } = window.jspdf;
    const doc = new jsPDF({ unit: "mm", format: "a4" });
    const pdfSafe = (s) => String(s).replace(/₹/g, "Rs. ");

    doc.setFontSize(16);
    doc.text(p.title, 14, 18);
    doc.setFontSize(9.5);
    doc.setTextColor(100);
    doc.text(`Generated: ${DB.formatDDMMYYYY(DB.todayIST())} IST  |  Records: ${p.txs.length}`, 14, 24);

    doc.autoTable({
      startY: 30,
      head: [["Total Income", "Total Expenses", "Net Balance", "Savings Rate"]],
      body: [[pdfSafe(DB.formatINR(p.inc)), pdfSafe(DB.formatINR(p.exp)), pdfSafe(DB.formatINR(p.net)), `${p.savPct}%`]],
      theme: "grid",
      headStyles: { fillColor: [17, 24, 39] },
    });

    if (p.breakdown.length) {
      doc.autoTable({
        startY: doc.lastAutoTable.finalY + 8,
        head: [["Group", "Income", "Expense", "Count"]],
        body: p.breakdown.map((b) => [b.label, pdfSafe(DB.formatINR(b.inc)), pdfSafe(DB.formatINR(b.exp)), String(b.count)]),
        theme: "striped",
        headStyles: { fillColor: [5, 150, 105] },
      });
    }

    doc.autoTable({
      startY: doc.lastAutoTable.finalY + 8,
      head: [["Date", "Type", "Category", "Description", "Method", "Amount"]],
      body: p.txs.slice(0, 200).map((t) => [
        DB.formatDDMMYYYY(t.txDate),
        t.txType.toUpperCase(),
        catName(t.categoryId),
        t.description,
        pmName(t.paymentMethodId),
        pdfSafe(DB.formatINR(t.amountPaise)),
      ]),
      theme: "striped",
      styles: { fontSize: 8 },
      headStyles: { fillColor: [17, 24, 39] },
    });

    const pages = doc.internal.getNumberOfPages();
    for (let i = 1; i <= pages; i++) {
      doc.setPage(i);
      doc.setFontSize(8);
      doc.text(`Personal Finance Manager · Page ${i} of ${pages}`, 14, 288);
    }
    const blob = doc.output("blob");
    downloadFile(blob, `pfm_${state.reportType}_${DB.todayIST()}.pdf`);
  }

  function exportMobileExcel(p) {
    if (typeof window.XLSX === "undefined") {
      showToast("Excel library not loaded.");
      return;
    }
    const wb = window.XLSX.utils.book_new();
    const sumData = [
      [p.title],
      ["Generated", DB.formatDDMMYYYY(DB.todayIST())],
      [],
      ["Metric", "Value (INR)"],
      ["Total Income", p.inc / 100],
      ["Total Expenses", p.exp / 100],
      ["Net Balance", p.net / 100],
      ["Savings Rate (%)", p.savPct],
    ];
    const wsSum = window.XLSX.utils.aoa_to_sheet(sumData);
    window.XLSX.utils.book_append_sheet(wb, wsSum, "Summary");

    const txRows = p.txs.map((t) => ({
      "Transaction ID": t.code || "",
      "Date": DB.formatDDMMYYYY(t.txDate),
      "Type": t.txType,
      "Category": catName(t.categoryId),
      "Description": t.description,
      "Amount (INR)": Number((t.amountPaise / 100).toFixed(2)),
      "Payment Method": pmName(t.paymentMethodId),
      "Merchant": t.merchant || "",
      "Tracker": trkName(t.trackerId) || "Unassigned",
    }));
    const wsTx = window.XLSX.utils.json_to_sheet(txRows.length ? txRows : [{ "Info": "No transactions" }]);
    window.XLSX.utils.book_append_sheet(wb, wsTx, "Transactions");

    const out = window.XLSX.write(wb, { bookType: "xlsx", type: "array" });
    downloadFile(new Blob([out], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }), `pfm_${state.reportType}_${DB.todayIST()}.xlsx`);
  }

  function exportMobileCSV(p) {
    const header = "Transaction ID,Date,Type,Category,Description,Amount(INR),PaymentMethod,Tracker\n";
    const rows = p.txs.map((t) => [
      t.code || "",
      DB.formatDDMMYYYY(t.txDate),
      t.txType,
      `"${catName(t.categoryId)}"`,
      `"${(t.description || "").replace(/"/g, '""')}"`,
      (t.amountPaise / 100).toFixed(2),
      `"${pmName(t.paymentMethodId)}"`,
      `"${trkName(t.trackerId)}"`,
    ].join(","));
    downloadFile(new Blob(["\uFEFF" + header + rows.join("\n")], { type: "text/csv;charset=utf-8" }), `pfm_${state.reportType}_${DB.todayIST()}.csv`);
  }

  async function openSyncSheet() {
    document.getElementById("sync-url-input").value = state.serverUrl || "";
    const su = document.getElementById("sync-user-input");
    if (su && !su.value) su.value = state.username || "";
    const last = await DB.getOne("meta", "last_sync");
    document.getElementById("sync-last-info").textContent = last ? `Last synced: ${last.value}` : "Not synced with Render yet.";

    const monthPrefix = DB.todayIST().slice(0, 7);
    const monthExp = state.transactions.filter((t) => t.txType === "expense" && t.txDate.startsWith(monthPrefix)).reduce((a, b) => a + b.amountPaise, 0);
    const wrap = document.getElementById("sync-sheet-budgets");
    wrap.innerHTML = state.budgets.map((b) => {
      let spent = monthExp;
      if (b.scope === "category" && b.categoryId) {
        spent = state.transactions.filter((t) => t.txType === "expense" && t.txDate.startsWith(monthPrefix) && t.categoryId === b.categoryId).reduce((a, x) => a + x.amountPaise, 0);
      } else if (b.scope === "tracker" && b.trackerId) {
        spent = state.transactions.filter((t) => t.txType === "expense" && t.trackerId === b.trackerId).reduce((a, x) => a + x.amountPaise, 0);
      }
      const pct = b.amountPaise > 0 ? Math.round((spent / b.amountPaise) * 1000) / 10 : 0;
      const badge = pct > 100 ? ["Exceeded", "badge-out"] : pct >= 75 ? [`${pct}% Alert`, "badge-warn"] : [`${pct}%`, "badge-in"];
      return `
        <div style="padding:8px 0;border-bottom:1px solid var(--border);">
          <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
            <strong>${escapeHtml(b.name)}</strong>
            <span class="badge ${badge[1]}">${badge[0]}</span>
          </div>
          <div class="progress-track" style="margin-bottom:4px;"><div class="progress-fill ${pct > 100 ? "over" : pct >= 75 ? "warn" : ""}" style="width:${Math.min(pct, 100)}%"></div></div>
          <div style="display:flex;justify-content:space-between;font-size:11.5px;" class="text-muted">
            <span class="num">${DB.formatINR(spent)} / ${DB.formatINR(b.amountPaise)}</span>
            <button class="btn btn-danger btn-sm" data-del-budget="${b.id}" style="padding:2px 8px;">Remove</button>
          </div>
        </div>
      `;
    }).join("") || `<p class="text-muted" style="font-size:12.5px;margin:4px 0;">No budgets configured.</p>`;

    wrap.querySelectorAll("[data-del-budget]").forEach((btn) => {
      btn.onclick = async () => {
        await DB.del("budgets", Number(btn.dataset.delBudget));
        await refreshState();
        openSyncSheet();
      };
    });
    document.getElementById("sync-sheet").classList.add("open");
  }

  function bindTxRowClicks(root) {
    root.querySelectorAll("[data-tx-id]").forEach((el) => {
      el.onclick = () => {
        const tx = state.transactions.find((x) => x.id === Number(el.dataset.txId));
        if (tx) openTxModal(tx);
      };
    });
  }

  function openTxModal(existing = null, defaultTrackerId = null) {
    state.pendingReceipts = [];
    const sheet = document.getElementById("tx-sheet");
    const form = document.getElementById("tx-form");
    document.getElementById("tx-sheet-title").textContent = existing ? "Transaction Details" : "Record Transaction";
    form.elements.id.value = existing ? existing.id : "";
    form.elements.code.value = existing ? (existing.code || DB.genTxCode(existing.txDate)) : "";
    form.elements.txType.value = existing ? existing.txType : "expense";
    form.elements.txDate.value = existing ? existing.txDate : DB.todayIST();
    form.elements.amount.value = existing ? (existing.amountPaise / 100).toFixed(2) : "";
    form.elements.description.value = existing ? existing.description : "";
    form.elements.merchant.value = existing ? existing.merchant || "" : "";
    form.elements.notes.value = existing ? existing.notes || "" : "";

    syncCatSelect(form.elements.txType.value, existing?.categoryId);
    form.elements.paymentMethodId.innerHTML = state.paymentMethods.map((p) => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
    if (existing) form.elements.paymentMethodId.value = existing.paymentMethodId;

    form.elements.trackerId.innerHTML = `<option value="">Unassigned (General)</option>` +
      state.trackers.map((t) => `<option value="${t.id}">[${escapeHtml(t.trackerType)}] ${escapeHtml(t.name)}</option>`).join("");
    form.elements.trackerId.value = existing?.trackerId || defaultTrackerId || "";

    const delBtn = document.getElementById("tx-delete-btn");
    delBtn.style.display = existing ? "inline-flex" : "none";
    delBtn.onclick = async () => {
      const atts = state.attachments.filter((a) => a.transactionId === existing.id);
      for (const a of atts) await DB.del("attachments", a.id);
      await DB.del("transactions", existing.id);
      sheet.classList.remove("open");
      await refreshState();
      showToast("Transaction deleted.");
      render();
    };

    renderReceiptSection(existing?.id || null);
    sheet.classList.add("open");
  }

  function syncCatSelect(txType, selectedId = null) {
    const sel = document.getElementById("tx-form").elements.categoryId;
    const filtered = state.categories.filter((c) => c.categoryType === txType);
    sel.innerHTML = filtered.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");
    if (selectedId && filtered.some((c) => c.id === selectedId)) sel.value = selectedId;
  }

  function renderReceiptSection(txId) {
    const wrap = document.getElementById("tx-receipts-list");
    const existing = txId ? state.attachments.filter((a) => a.transactionId === txId) : [];
    const htmlExisting = existing.map((a) => {
      const url = URL.createObjectURL(new Blob([a.data], { type: a.mimeType }));
      return `
        <div style="margin-top:8px;padding:8px;border:1px solid var(--border);border-radius:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;">
            <strong>${escapeHtml(a.fileName)}</strong>
            <a href="${url}" download="${escapeHtml(a.fileName)}" class="btn btn-secondary btn-sm">Save</a>
          </div>
          ${a.mimeType.startsWith("image/") ? `<img src="${url}" style="max-width:100%;max-height:180px;margin-top:6px;border-radius:6px;">` : ""}
        </div>
      `;
    }).join("");

    const htmlPending = state.pendingReceipts.map((p) =>
      `<span class="badge badge-neutral" style="margin-top:6px;margin-right:6px;">Ready: ${escapeHtml(p.fileName)}</span>`
    ).join("");
    wrap.innerHTML = htmlPending + htmlExisting;
  }

  function openTrackerModal() {
    document.getElementById("tracker-form").reset();
    document.getElementById("tracker-sheet").classList.add("open");
  }

  function openBudgetModal() {
    const form = document.getElementById("budget-form");
    form.reset();
    form.elements.categoryId.innerHTML = `<option value="">None</option>` +
      state.categories.filter((c) => c.categoryType === "expense").map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");
    form.elements.trackerId.innerHTML = `<option value="">None</option>` +
      state.trackers.map((t) => `<option value="${t.id}">${escapeHtml(t.name)}</option>`).join("");
    document.getElementById("budget-sheet").classList.add("open");
  }

  function exportMobileJSON() {
    const payload = {
      exportedAt: new Date().toISOString(),
      trackers: state.trackers,
      transactions: state.transactions,
      budgets: state.budgets,
    };
    downloadFile(new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }), `pfm_backup_${DB.todayIST()}.json`);
  }

  async function importMobileJSON(e) {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      const trkMap = {};
      for (const tr of data.trackers || []) {
        const oldId = tr.id;
        delete tr.id;
        trkMap[oldId] = await DB.put("trackers", tr);
      }
      let added = 0;
      for (const tx of data.transactions || []) {
        delete tx.id;
        if (!tx.code) tx.code = DB.genTxCode(tx.txDate);
        if (tx.trackerId && trkMap[tx.trackerId]) tx.trackerId = trkMap[tx.trackerId];
        await DB.put("transactions", tx);
        added++;
      }
      await refreshState();
      showToast(`Restored ${added} transaction(s).`);
      render();
    } catch (err) {
      showToast("Invalid backup JSON file.");
    }
  }

  function downloadFile(blob, filename) {
    if (window.AndroidBridge && typeof window.AndroidBridge.saveBase64File === "function") {
      const reader = new FileReader();
      reader.onloadend = () => {
        const base64 = String(reader.result || "").split(",")[1] || "";
        window.AndroidBridge.saveBase64File(base64, blob.type || "application/octet-stream", filename);
      };
      reader.readAsDataURL(blob);
      return;
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    showToast(`Exported ${filename}`);
  }

  function bindGlobalEvents() {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.onclick = () => { state.tab = b.dataset.tab; state.selectedTrackerId = null; render(); };
    });
    document.getElementById("m-fab-add").onclick = () => openTxModal();
    document.getElementById("m-sync-open-btn").onclick = openSyncSheet;
    document.getElementById("m-theme-btn").onclick = async () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      await DB.put("meta", { key: "theme", value: next });
      render();
    };
    document.getElementById("m-logout-btn").onclick = async () => {
      state.authenticated = false;
      const authMeta = await DB.getOne("meta", "auth_user");
      const pinMeta = await DB.getOne("meta", "app_pin");
      setupAuthGate(authMeta, pinMeta);
      showToast("Signed out.");
    };

    const setPinBtn = document.getElementById("set-pin-btn");
    if (setPinBtn) {
      setPinBtn.onclick = async () => {
        const pin = prompt("Enter a 4-digit Quick PIN (leave blank to disable PIN unlock):");
        if (pin === null) return;
        const clean = pin.trim();
        await DB.put("meta", { key: "app_pin", value: clean });
        showToast(clean ? "Quick PIN enabled." : "Quick PIN disabled.");
      };
    }

    document.querySelectorAll("[data-close-sheet]").forEach((b) => {
      b.onclick = () => document.getElementById(b.dataset.closeSheet).classList.remove("open");
    });

    document.getElementById("sync-config-form").onsubmit = async (e) => {
      e.preventDefault();
      await performRenderSync(false);
      openSyncSheet();
    };
    document.getElementById("add-budget-btn").onclick = openBudgetModal;
    document.getElementById("export-backup-btn").onclick = exportMobileJSON;
    document.getElementById("import-backup-btn").onclick = () => document.getElementById("restore-json-input").click();
    document.getElementById("restore-json-input").onchange = importMobileJSON;

    const txForm = document.getElementById("tx-form");
    txForm.elements.txType.onchange = (e) => syncCatSelect(e.target.value);

    const dropzone = document.getElementById("m-dropzone");
    const fileInput = document.getElementById("m-receipt-input");
    dropzone.onclick = () => fileInput.click();
    fileInput.onchange = async () => {
      for (const f of fileInput.files) {
        const buf = await f.arrayBuffer();
        state.pendingReceipts.push({ fileName: f.name, mimeType: f.type || "application/octet-stream", data: buf });
      }
      renderReceiptSection(txForm.elements.id.value ? Number(txForm.elements.id.value) : null);
    };

    txForm.onsubmit = async (e) => {
      e.preventDefault();
      try {
        const paise = DB.toPaise(txForm.elements.amount.value);
        if (paise <= 0) throw new Error("Amount must be > 0");
        const txDate = txForm.elements.txDate.value || DB.todayIST();
        const rec = {
          code: txForm.elements.code.value || DB.genTxCode(txDate),
          txDate,
          txType: txForm.elements.txType.value,
          amountPaise: paise,
          categoryId: Number(txForm.elements.categoryId.value),
          paymentMethodId: Number(txForm.elements.paymentMethodId.value),
          trackerId: txForm.elements.trackerId.value ? Number(txForm.elements.trackerId.value) : null,
          description: txForm.elements.description.value.trim(),
          merchant: txForm.elements.merchant.value.trim(),
          notes: txForm.elements.notes.value.trim(),
          isDemo: false,
          createdAt: new Date().toISOString(),
        };
        if (txForm.elements.id.value) rec.id = Number(txForm.elements.id.value);
        const savedId = await DB.put("transactions", rec);
        for (const p of state.pendingReceipts) {
          await DB.put("attachments", { transactionId: savedId, fileName: p.fileName, mimeType: p.mimeType, data: p.data });
        }
        document.getElementById("tx-sheet").classList.remove("open");
        await refreshState();
        showToast("Saved on device.");
        render();
      } catch (err) {
        showToast(err.message || "Invalid input");
      }
    };

    document.getElementById("tracker-form").onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      const bud = f.elements.plannedBudget.value ? DB.toPaise(f.elements.plannedBudget.value) : 0;
      await DB.put("trackers", {
        name: f.elements.name.value.trim(),
        trackerType: f.elements.trackerType.value,
        destination: f.elements.destination.value.trim(),
        plannedBudgetPaise: bud,
        color: f.elements.color.value || "#059669",
        status: "active",
        isDemo: false,
      });
      document.getElementById("tracker-sheet").classList.remove("open");
      await refreshState();
      showToast("Tracker created.");
      render();
    };

    document.getElementById("budget-form").onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      await DB.put("budgets", {
        name: f.elements.name.value.trim(),
        scope: f.elements.scope.value,
        amountPaise: DB.toPaise(f.elements.amount.value),
        categoryId: f.elements.categoryId.value ? Number(f.elements.categoryId.value) : null,
        trackerId: f.elements.trackerId.value ? Number(f.elements.trackerId.value) : null,
        isDemo: false,
      });
      document.getElementById("budget-sheet").classList.remove("open");
      await refreshState();
      showToast("Budget saved.");
      if (document.getElementById("sync-sheet").classList.contains("open")) openSyncSheet();
      render();
    };
  }

  function escapeHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
