/* 100% Local On-Device Mobile Storage (IndexedDB) + Auth + Render Two-Way Sync */

window.PFMMobileDB = (function () {
  "use strict";

  const DB_NAME = "pfm_mobile_local_v1";
  const DB_VERSION = 1;
  let dbInstance = null;

  const DEFAULT_EXPENSE_CATS = [
    ["Food", "#f97316", true], ["Rent", "#8b5cf6", false], ["Groceries", "#22c55e", false],
    ["Transportation", "#3b82f6", true], ["Shopping", "#ec4899", true], ["Entertainment", "#a855f7", false],
    ["Electricity", "#eab308", false], ["Internet", "#06b6d4", false], ["Medical", "#ef4444", false],
    ["Education", "#0ea5e9", false], ["Travel", "#14b8a6", true], ["Subscriptions", "#6366f1", false],
    ["Personal care", "#f43f5e", false], ["Accommodation", "#0284c7", true], ["Tickets", "#d946ef", true],
    ["Activities", "#10b981", true], ["Local transport", "#2563eb", true], ["Emergency", "#dc2626", true],
    ["Other", "#64748b", true]
  ];
  const DEFAULT_INCOME_CATS = [
    ["Salary", "#10b981"], ["Freelance", "#06b6d4"], ["Business", "#6366f1"],
    ["Interest", "#eab308"], ["Gifts", "#ec4899"], ["Other", "#64748b"]
  ];
  const DEFAULT_METHODS = [
    ["UPI", "upi"], ["Cash", "cash"], ["Bank transfer", "bank_transfer"],
    ["Debit card", "debit_card"], ["Credit card", "credit_card"], ["Other", "other"]
  ];

  function open() {
    if (dbInstance) return Promise.resolve(dbInstance);
    return new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = (e) => {
        const db = e.target.result;
        if (!db.objectStoreNames.contains("meta")) db.createObjectStore("meta", { keyPath: "key" });
        if (!db.objectStoreNames.contains("categories")) db.createObjectStore("categories", { keyPath: "id", autoIncrement: true });
        if (!db.objectStoreNames.contains("payment_methods")) db.createObjectStore("payment_methods", { keyPath: "id", autoIncrement: true });
        if (!db.objectStoreNames.contains("trackers")) db.createObjectStore("trackers", { keyPath: "id", autoIncrement: true });
        if (!db.objectStoreNames.contains("transactions")) db.createObjectStore("transactions", { keyPath: "id", autoIncrement: true });
        if (!db.objectStoreNames.contains("budgets")) db.createObjectStore("budgets", { keyPath: "id", autoIncrement: true });
        if (!db.objectStoreNames.contains("attachments")) db.createObjectStore("attachments", { keyPath: "id", autoIncrement: true });
      };
      req.onsuccess = async () => {
        dbInstance = req.result;
        await ensureDefaults();
        resolve(dbInstance);
      };
      req.onerror = () => reject(req.error);
    });
  }

  function txStore(name, mode = "readonly") {
    return dbInstance.transaction(name, mode).objectStore(name);
  }

  function getAll(storeName) {
    return new Promise((resolve, reject) => {
      const req = txStore(storeName).getAll();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => reject(req.error);
    });
  }

  function getOne(storeName, key) {
    return new Promise((resolve, reject) => {
      const req = txStore(storeName).get(key);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => reject(req.error);
    });
  }

  function put(storeName, obj) {
    return new Promise((resolve, reject) => {
      const req = txStore(storeName, "readwrite").put(obj);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }

  function del(storeName, key) {
    return new Promise((resolve, reject) => {
      const req = txStore(storeName, "readwrite").delete(key);
      req.onsuccess = () => resolve();
      req.onerror = () => reject(req.error);
    });
  }

  async function ensureDefaults() {
    const cats = await getAll("categories");
    if (cats.length === 0) {
      for (const [name, color, isTrip] of DEFAULT_EXPENSE_CATS) {
        await put("categories", { name, categoryType: "expense", color, isTrip });
      }
      for (const [name, color] of DEFAULT_INCOME_CATS) {
        await put("categories", { name, categoryType: "income", color, isTrip: false });
      }
    }
    const pms = await getAll("payment_methods");
    if (pms.length === 0) {
      for (const [name, code] of DEFAULT_METHODS) {
        await put("payment_methods", { name, code });
      }
    }
    const theme = await getOne("meta", "theme");
    if (!theme) await put("meta", { key: "theme", value: "dark" });
  }

  async function sha256(text) {
    const data = new TextEncoder().encode(text);
    const hash = await crypto.subtle.digest("SHA-256", data);
    return Array.from(new Uint8Array(hash)).map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  function genTxCode(txDate) {
    const d = (txDate || todayIST()).replace(/-/g, "");
    const rnd = Math.random().toString(16).slice(2, 8).toUpperCase();
    return `TXN-${d}-M${rnd}`;
  }

  function toPaise(val) {
    const clean = String(val ?? "").replace(/[₹,\s]/g, "");
    if (!clean || isNaN(Number(clean))) throw new Error("Invalid amount");
    const parts = clean.split(".");
    const whole = parseInt(parts[0] || "0", 10);
    const frac = ((parts[1] || "") + "00").slice(0, 2);
    const sign = clean.startsWith("-") ? -1 : 1;
    return sign * (Math.abs(whole) * 100 + parseInt(frac, 10));
  }

  function formatINR(paise) {
    const p = Math.round(Number(paise || 0));
    const neg = p < 0;
    const abs = Math.abs(p);
    const rupees = Math.floor(abs / 100).toString();
    const dec = String(abs % 100).padStart(2, "0");
    let grouped = rupees;
    if (rupees.length > 3) {
      const last3 = rupees.slice(-3);
      let rest = rupees.slice(0, -3);
      const pairs = [];
      while (rest.length > 2) {
        pairs.unshift(rest.slice(-2));
        rest = rest.slice(0, -2);
      }
      if (rest) pairs.unshift(rest);
      grouped = pairs.join(",") + "," + last3;
    }
    return `${neg ? "-" : ""}₹${grouped}.${dec}`;
  }

  function todayIST() {
    const now = new Date();
    const utc = now.getTime() + now.getTimezoneOffset() * 60000;
    const ist = new Date(utc + 5.5 * 3600000);
    return ist.toISOString().slice(0, 10);
  }

  function formatDDMMYYYY(iso) {
    if (!iso || iso.length < 10) return "";
    const [y, m, d] = iso.slice(0, 10).split("-");
    return `${d}-${m}-${y}`;
  }

  async function applyServerSnapshot(snap) {
    // Merge categories from server
    const localCats = await getAll("categories");
    const catByKey = new Map(localCats.map((c) => [`${c.name.toLowerCase()}|${c.categoryType}`, c]));
    for (const sc of snap.categories || []) {
      const key = `${sc.name.toLowerCase()}|${sc.categoryType}`;
      if (!catByKey.has(key)) {
        const id = await put("categories", { name: sc.name, categoryType: sc.categoryType, color: sc.color || "#10b981", isTrip: !!sc.isTrip });
        catByKey.set(key, { id, name: sc.name, categoryType: sc.categoryType });
      }
    }

    const localPms = await getAll("payment_methods");
    const pmByCode = new Map(localPms.map((p) => [p.code, p]));

    // Merge trackers (map serverId -> localId)
    const localTrks = await getAll("trackers");
    const trkByKey = new Map(localTrks.map((t) => [`${t.name.toLowerCase()}|${t.trackerType}`, t]));
    const serverTrkToLocal = new Map();
    for (const st of snap.trackers || []) {
      const key = `${st.name.toLowerCase()}|${st.trackerType}`;
      let local = trkByKey.get(key);
      if (!local) {
        const id = await put("trackers", {
          name: st.name,
          trackerType: st.trackerType,
          destination: st.destination || "",
          startDate: st.startDate || null,
          endDate: st.endDate || null,
          plannedBudgetPaise: st.plannedBudgetPaise || 0,
          status: st.status || "active",
          color: st.color || "#059669",
          description: st.description || "",
          isDemo: false,
        });
        local = { id, name: st.name, trackerType: st.trackerType };
        trkByKey.set(key, local);
      }
      if (st.serverId != null) serverTrkToLocal.set(st.serverId, local.id);
    }

    // Merge transactions by unique code (zero duplicates)
    const localTxs = await getAll("transactions");
    const txCodes = new Set(localTxs.map((t) => t.code).filter(Boolean));
    let pulled = 0;
    for (const stx of snap.transactions || []) {
      if (stx.isDemo || txCodes.has(stx.code)) continue;
      const cat = catByKey.get(`${(stx.categoryName || "other").toLowerCase()}|${stx.txType}`) || localCats[0];
      const pm = pmByCode.get(stx.paymentMethodCode) || localPms[0];
      const trkId = stx.trackerServerId ? (serverTrkToLocal.get(stx.trackerServerId) || null) : null;
      await put("transactions", {
        code: stx.code,
        txDate: stx.txDate,
        txType: stx.txType,
        amountPaise: stx.amountPaise,
        categoryId: cat.id,
        subcategory: stx.subcategory || "",
        description: stx.description,
        paymentMethodId: pm.id,
        merchant: stx.merchant || "",
        notes: stx.notes || "",
        trackerId: trkId,
        isDemo: false,
        createdAt: new Date().toISOString(),
      });
      txCodes.add(stx.code);
      pulled++;
    }

    // Merge budgets
    const localBuds = await getAll("budgets");
    const budKeys = new Set(localBuds.map((b) => `${b.name.toLowerCase()}|${b.scope}`));
    for (const sb of snap.budgets || []) {
      if (sb.isDemo) continue;
      const key = `${sb.name.toLowerCase()}|${sb.scope}`;
      if (budKeys.has(key)) continue;
      const cat = sb.categoryName ? catByKey.get(`${sb.categoryName.toLowerCase()}|expense`) : null;
      const trkId = sb.trackerServerId ? (serverTrkToLocal.get(sb.trackerServerId) || null) : null;
      await put("budgets", {
        name: sb.name,
        scope: sb.scope,
        amountPaise: sb.amountPaise,
        categoryId: cat ? cat.id : null,
        trackerId: trkId,
        isDemo: false,
      });
      budKeys.add(key);
    }

    return pulled;
  }

  return {
    open, getAll, getOne, put, del,
    sha256, genTxCode, toPaise, formatINR, todayIST, formatDDMMYYYY,
    applyServerSnapshot,
  };
})();
