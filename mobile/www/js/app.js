/* Personal Finance Manager — 100% On-Device Offline Mobile Application */

(function () {
  "use strict";

  const DB = window.PFMMobileDB;
  let state = {
    tab: "home",
    period: "this_month",
    selectedTrackerId: null,
    searchQuery: "",
    txTypeFilter: "",
    reportType: "monthly",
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

    const pinMeta = await DB.getOne("meta", "app_pin");
    if (pinMeta?.value) {
      showPinGate(pinMeta.value);
    }

    await refreshState();
    bindGlobalEvents();
    render();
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
    setTimeout(() => el.remove(), 3200);
  }

  function showPinGate(expectedPin) {
    const gate = document.getElementById("pin-overlay");
    const input = document.getElementById("pin-unlock-input");
    const err = document.getElementById("pin-error");
    gate.classList.add("open");
    document.getElementById("pin-unlock-form").onsubmit = (e) => {
      e.preventDefault();
      if (input.value === expectedPin) {
        gate.classList.remove("open");
        input.value = "";
        err.textContent = "";
      } else {
        err.textContent = "Incorrect PIN. Try again.";
      }
    };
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
    if (period === "this_month") {
      return [`${today.slice(0, 7)}-01`, today, "This Month"];
    }
    if (period === "prev_month") {
      const prev = new Date(y, m - 2, 1);
      const end = new Date(y, m - 1, 0);
      return [prev.toISOString().slice(0, 10), end.toISOString().slice(0, 10), "Prev Month"];
    }
    if (period === "year") {
      return [`${y}-01-01`, `${y}-12-31`, `Year ${y}`];
    }
    return [null, null, "All Time"];
  }

  function catName(id) { return state.categories.find((c) => c.id === id)?.name || "Other"; }
  function catColor(id) { return state.categories.find((c) => c.id === id)?.color || "#64748b"; }
  function pmName(id) { return state.paymentMethods.find((p) => p.id === id)?.name || "Other"; }
  function trkName(id) { return state.trackers.find((t) => t.id === id)?.name || ""; }

  function render() {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === state.tab);
    });
    const root = document.getElementById("app-view");
    if (state.tab === "home") renderHome(root);
    else if (state.tab === "ledger") renderLedger(root);
    else if (state.tab === "trackers") renderTrackers(root);
    else if (state.tab === "more") renderMore(root);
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

    // Category breakdown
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
        ` : `<p class="text-muted" style="margin:6px 0;font-size:13px;">No expenses recorded for ${label}. Tap + below to add one or load Demo Data in More.</p>`}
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
    const htBtn = document.getElementById("home-to-trackers");
    if (htBtn) htBtn.onclick = () => { state.tab = "trackers"; render(); };
    bindTxRowClicks(root);
    renderHomeCharts(inc, exp, topCats);
  }

  function renderHomeCharts(inc, exp, topCats) {
    if (typeof Chart === "undefined") return;
    if (cashflowChart) cashflowChart.destroy();
    if (trendChart) trendChart.destroy();
    if (catChart) catChart.destroy();

    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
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
            y: { beginAtZero: true, ticks: { color: textColor, callback: (v) => "₹" + Number(v).toLocaleString("en-IN") } },
          },
        },
      });
    }

    const cCtx = document.getElementById("m-cat-chart");
    const trCtx = document.getElementById("m-trend-chart");
    if (trCtx) {
      const today = DB.todayIST();
      const [cy, cm] = today.split("-").map(Number);
      const months = [];
      for (let i = 5; i >= 0; i--) {
        const d = new Date(cy, cm - 1 - i, 1);
        const ym = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
        const label = d.toLocaleString("en-US", { month: "short" });
        const sumExp = state.transactions
          .filter((t) => t.txType === "expense" && t.txDate.startsWith(ym))
          .reduce((a, b) => a + b.amountPaise, 0);
        months.push({ label, val: sumExp / 100 });
      }
      trendChart = new Chart(trCtx, {
        type: "line",
        data: {
          labels: months.map((m) => m.label),
          datasets: [{
            label: "Expenses",
            data: months.map((m) => m.val),
            borderColor: "#10b981",
            backgroundColor: "rgba(16, 185, 129, 0.14)",
            borderWidth: 2,
            fill: true,
            tension: 0.32,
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
    if (cCtx && topCats.length) {
      catChart = new Chart(cCtx, {
        type: "doughnut",
        data: {
          labels: topCats.map((c) => c.name),
          datasets: [{ data: topCats.map((c) => c.amt / 100), backgroundColor: topCats.map((c) => c.color), borderWidth: 0 }],
        },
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
          for (const t of txs) {
            t.trackerId = null;
            await DB.put("transactions", t);
          }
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

  function renderMore(root) {
    const monthPrefix = DB.todayIST().slice(0, 7);
    const monthExp = state.transactions
      .filter((t) => t.txType === "expense" && t.txDate.startsWith(monthPrefix))
      .reduce((a, b) => a + b.amountPaise, 0);

    root.innerHTML = `
      <div class="card">
        <div class="card-head">
          <h3>Budgets &amp; Threshold Alerts</h3>
          <button class="btn btn-primary btn-sm" id="add-budget-btn">+ Budget</button>
        </div>
        ${state.budgets.map((b) => {
          let spent = monthExp;
          if (b.scope === "category" && b.categoryId) {
            spent = state.transactions.filter((t) => t.txType === "expense" && t.txDate.startsWith(monthPrefix) && t.categoryId === b.categoryId).reduce((a, x) => a + x.amountPaise, 0);
          } else if (b.scope === "tracker" && b.trackerId) {
            spent = state.transactions.filter((t) => t.txType === "expense" && t.trackerId === b.trackerId).reduce((a, x) => a + x.amountPaise, 0);
          }
          const pct = b.amountPaise > 0 ? Math.round((spent / b.amountPaise) * 1000) / 10 : 0;
          const badge = pct > 100 ? ["Exceeded", "badge-out"] : pct >= 75 ? [`${pct}% Alert`, "badge-warn"] : [`${pct}%`, "badge-in"];
          return `
            <div style="padding:10px 0;border-bottom:1px solid var(--border);">
              <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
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
        }).join("") || `<p class="text-muted">No budgets configured.</p>`}
      </div>

      <div class="card">
        <div class="card-head"><h3>On-Device Storage &amp; Exports</h3></div>
        <p class="text-muted" style="font-size:12.5px;margin:0 0 12px;">
          All financial records and PDF/image receipts are stored privately on your phone (IndexedDB) and never sent to any external server.
        </p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">
          <button class="btn btn-secondary btn-sm" id="export-csv-btn">Export CSV Report</button>
          <button class="btn btn-secondary btn-sm" id="export-backup-btn">Export Full JSON Backup</button>
          <button class="btn btn-secondary btn-sm" id="import-backup-btn">Restore JSON Backup</button>
          <button class="btn btn-secondary btn-sm" id="set-pin-btn">Set / Clear App PIN</button>
        </div>
        <input type="file" id="restore-json-input" accept=".json" hidden>
      </div>

      <div class="card">
        <div class="card-head"><h3>Sample Demo Records</h3></div>
        <div style="display:flex;gap:8px;">
          <button class="btn btn-secondary btn-sm" id="mob-seed-demo" style="flex:1;">Load Demo Data</button>
          <button class="btn btn-danger btn-sm" id="mob-clear-demo" style="flex:1;">Clear Demo Only</button>
        </div>
      </div>
    `;

    root.querySelectorAll("[data-del-budget]").forEach((btn) => {
      btn.onclick = async () => {
        await DB.del("budgets", Number(btn.dataset.delBudget));
        await refreshState();
        renderMore(root);
      };
    });
    document.getElementById("add-budget-btn").onclick = openBudgetModal;
    document.getElementById("export-csv-btn").onclick = exportMobileCSV;
    document.getElementById("export-backup-btn").onclick = exportMobileJSON;
    document.getElementById("import-backup-btn").onclick = () => document.getElementById("restore-json-input").click();
    document.getElementById("restore-json-input").onchange = importMobileJSON;
    document.getElementById("set-pin-btn").onclick = async () => {
      const pin = prompt("Enter a 4-digit PIN to lock the app (leave blank to disable):");
      if (pin === null) return;
      await DB.put("meta", { key: "app_pin", value: pin.trim() });
      showToast(pin.trim() ? "App PIN enabled locally." : "App PIN disabled.");
    };
    document.getElementById("mob-seed-demo").onclick = async () => {
      const res = await DB.seedDemoData();
      await refreshState();
      showToast(res.alreadyPresent ? "Demo data already loaded." : `Loaded ${res.added} demo records.`);
      render();
    };
    document.getElementById("mob-clear-demo").onclick = async () => {
      const n = await DB.clearDemoData();
      await refreshState();
      showToast(`Cleared ${n} demo record(s). Real data kept.`);
      render();
    };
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

  function exportMobileCSV() {
    const header = "Date,Type,Category,Description,Amount(INR),PaymentMethod,Tracker\n";
    const rows = state.transactions.map((t) =>
      [
        DB.formatDDMMYYYY(t.txDate),
        t.txType,
        `"${catName(t.categoryId)}"`,
        `"${(t.description || "").replace(/"/g, '""')}"`,
        (t.amountPaise / 100).toFixed(2),
        `"${pmName(t.paymentMethodId)}"`,
        `"${trkName(t.trackerId)}"`,
      ].join(",")
    );
    downloadFile(new Blob(["\uFEFF" + header + rows.join("\n")], { type: "text/csv;charset=utf-8" }), `finance_${DB.todayIST()}.csv`);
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
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    showToast(`Saved ${filename}`);
  }

  function bindGlobalEvents() {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.onclick = () => { state.tab = b.dataset.tab; state.selectedTrackerId = null; render(); };
    });
    document.getElementById("m-fab-add").onclick = () => openTxModal();
    document.getElementById("m-theme-btn").onclick = async () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      await DB.put("meta", { key: "theme", value: next });
      render();
    };

    document.querySelectorAll("[data-close-sheet]").forEach((b) => {
      b.onclick = () => document.getElementById(b.dataset.closeSheet).classList.remove("open");
    });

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
        const rec = {
          txDate: txForm.elements.txDate.value || DB.todayIST(),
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
        showToast("Saved to phone storage.");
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
      render();
    };
  }

  function escapeHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
