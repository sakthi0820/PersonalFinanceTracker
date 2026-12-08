/* 100% Local On-Device Mobile Storage (IndexedDB) + Integer-Paise Math + IST Dates */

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
    if (!theme) await put("meta", { key: "theme", value: "light" });
  }

  // Exact Integer-Paise Helpers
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

  async function seedDemoData() {
    const existing = await getAll("transactions");
    if (existing.some((t) => t.isDemo)) return { added: 0, alreadyPresent: true };

    const cats = await getAll("categories");
    const pms = await getAll("payment_methods");
    const catByName = (name, type) => cats.find((c) => c.name === name && c.categoryType === type) || cats[0];
    const pmByCode = (code) => pms.find((p) => p.code === code) || pms[0];

    const today = todayIST();
    const monthPrefix = today.slice(0, 7);

    const delhiId = await put("trackers", {
      name: "Delhi Heritage Trip",
      trackerType: "trip",
      destination: "New Delhi & Agra",
      startDate: `${monthPrefix}-02`,
      endDate: `${monthPrefix}-06`,
      plannedBudgetPaise: 3500000,
      status: "completed",
      color: "#0284c7",
      description: "5-day heritage & food trip",
      isDemo: true,
    });

    const coorgId = await put("trackers", {
      name: "Coorg Weekend Trip",
      trackerType: "trip",
      destination: "Madikeri, Coorg",
      startDate: today,
      endDate: today,
      plannedBudgetPaise: 1800000,
      status: "active",
      color: "#059669",
      description: "Coffee estate & road trip",
      isDemo: true,
    });

    const samples = [
      { txDate: `${monthPrefix}-01`, txType: "income", amountPaise: 8800000, categoryId: catByName("Salary", "income").id, paymentMethodId: pmByCode("bank_transfer").id, description: "Monthly Salary Credit", merchant: "Employer Payroll", trackerId: null },
      { txDate: `${monthPrefix}-02`, txType: "expense", amountPaise: 1850000, categoryId: catByName("Rent", "expense").id, paymentMethodId: pmByCode("bank_transfer").id, description: "Apartment Monthly Rent", merchant: "Prestige Residency", trackerId: null },
      { txDate: `${monthPrefix}-03`, txType: "expense", amountPaise: 389000, categoryId: catByName("Groceries", "expense").id, paymentMethodId: pmByCode("upi").id, description: "Weekly Fresh Groceries", merchant: "BigBasket", trackerId: null },
      { txDate: `${monthPrefix}-04`, txType: "expense", amountPaise: 235000, categoryId: catByName("Electricity", "expense").id, paymentMethodId: pmByCode("upi").id, description: "Electricity Bill", merchant: "BESCOM", trackerId: null },
      { txDate: `${monthPrefix}-02`, txType: "expense", amountPaise: 1140000, categoryId: catByName("Transportation", "expense").id, paymentMethodId: pmByCode("credit_card").id, description: "Round-trip Flight", merchant: "IndiGo", trackerId: delhiId },
      { txDate: `${monthPrefix}-03`, txType: "expense", amountPaise: 850000, categoryId: catByName("Accommodation", "expense").id, paymentMethodId: pmByCode("credit_card").id, description: "Boutique Hotel Stay", merchant: "Bloomrooms", trackerId: delhiId },
      { txDate: `${monthPrefix}-04`, txType: "expense", amountPaise: 245000, categoryId: catByName("Food", "expense").id, paymentMethodId: pmByCode("upi").id, description: "Old Delhi Food Walk", merchant: "Chandni Chowk", trackerId: delhiId },
      { txDate: today, txType: "expense", amountPaise: 620000, categoryId: catByName("Accommodation", "expense").id, paymentMethodId: pmByCode("upi").id, description: "Coorg Homestay", merchant: "Coorg Mist", trackerId: coorgId },
      { txDate: today, txType: "expense", amountPaise: 340000, categoryId: catByName("Transportation", "expense").id, paymentMethodId: pmByCode("upi").id, description: "Fuel & Highway Tolls", merchant: "IndianOil", trackerId: coorgId },
    ];

    for (let i = 0; i < samples.length; i++) {
      const s = samples[i];
      const d = s.txDate > today ? today : s.txDate;
      await put("transactions", {
        ...s,
        txDate: d,
        code: `TXN-MOB-${i + 1}`,
        subcategory: "",
        notes: "",
        isDemo: true,
        createdAt: new Date().toISOString(),
      });
    }

    await put("budgets", {
      name: "Monthly Spending Cap",
      scope: "monthly",
      amountPaise: 6500000,
      categoryId: null,
      trackerId: null,
      isDemo: true,
    });

    return { added: samples.length, alreadyPresent: false };
  }

  async function clearDemoData() {
    const txs = await getAll("transactions");
    let removed = 0;
    for (const t of txs) {
      if (t.isDemo) {
        await del("transactions", t.id);
        removed++;
      }
    }
    const trks = await getAll("trackers");
    for (const tr of trks) {
      if (tr.isDemo) await del("trackers", tr.id);
    }
    const buds = await getAll("budgets");
    for (const b of buds) {
      if (b.isDemo) await del("budgets", b.id);
    }
    return removed;
  }

  return {
    open, getAll, getOne, put, del,
    toPaise, formatINR, todayIST, formatDDMMYYYY,
    seedDemoData, clearDemoData
  };
})();
