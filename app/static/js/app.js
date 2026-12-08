/* Core interactive app behavior: Theme toggle, modals, confirm dialog, toasts, dropzone, duplicate guard */

(function () {
  "use strict";

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

  // Register Service Worker & handle PWA Install App prompt
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  let deferredInstallPrompt = null;
  const installBtn = document.getElementById("pwa-install-btn");
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    if (installBtn) installBtn.style.display = "inline-flex";
  });
  if (installBtn) {
    installBtn.addEventListener("click", async () => {
      if (!deferredInstallPrompt) return;
      deferredInstallPrompt.prompt();
      await deferredInstallPrompt.userChoice;
      deferredInstallPrompt = null;
      installBtn.style.display = "none";
    });
  }

  // Toast helper
  window.showToast = function (message, level = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast ${level}`;
    toast.innerHTML = `<span>${escapeHtml(message)}</span><button type="button" class="btn btn-ghost btn-sm" style="padding:2px 6px;" aria-label="Dismiss">&times;</button>`;
    toast.querySelector("button").addEventListener("click", () => toast.remove());
    container.appendChild(toast);
    setTimeout(() => {
      if (toast.parentNode) toast.remove();
    }, 5200);
  };

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  // Auto-dismiss server flashed toasts
  document.querySelectorAll(".toast[data-autohide='1']").forEach((el) => {
    setTimeout(() => el.remove(), 5500);
  });

  // Theme Toggle (persists to server settings)
  const themeBtn = document.getElementById("theme-toggle-btn");
  if (themeBtn) {
    themeBtn.addEventListener("click", async () => {
      const html = document.documentElement;
      const nextTheme = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
      html.setAttribute("data-theme", nextTheme);
      try {
        await fetch("/settings/api/theme", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({ theme: nextTheme }),
        });
      } catch (e) {
        // Ignore offline error
      }
      window.dispatchEvent(new CustomEvent("pfm:theme-changed", { detail: { theme: nextTheme } }));
    });
  }

  // Mobile sidebar drawer
  const sidebar = document.getElementById("app-sidebar");
  const menuBtn = document.getElementById("mobile-menu-btn");
  if (menuBtn && sidebar) {
    menuBtn.addEventListener("click", () => sidebar.classList.toggle("mobile-open"));
    document.addEventListener("click", (e) => {
      if (
        sidebar.classList.contains("mobile-open") &&
        !sidebar.contains(e.target) &&
        !menuBtn.contains(e.target)
      ) {
        sidebar.classList.remove("mobile-open");
      }
    });
  }

  // Alerts dropdown
  const alertBtn = document.getElementById("alerts-toggle-btn");
  const alertMenu = document.getElementById("alerts-dropdown-menu");
  if (alertBtn && alertMenu) {
    alertBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      alertMenu.classList.toggle("open");
    });
    document.addEventListener("click", () => alertMenu.classList.remove("open"));
  }

  // Generic Modal open/close
  window.openModal = function (modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.add("open");
  };
  window.closeModal = function (modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.remove("open");
  };

  document.querySelectorAll("[data-open-modal]").forEach((btn) => {
    btn.addEventListener("click", () => window.openModal(btn.getAttribute("data-open-modal")));
  });
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => window.closeModal(btn.getAttribute("data-close-modal")));
  });
  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.remove("open");
    });
  });

  // Confirmation Dialog for destructive forms (`data-confirm="Message"`)
  const confirmModal = document.getElementById("confirm-modal");
  const confirmMsg = document.getElementById("confirm-modal-message");
  const confirmOk = document.getElementById("confirm-modal-ok");
  let pendingForm = null;

  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (form.dataset && form.dataset.confirm && !form.dataset.confirmed) {
      e.preventDefault();
      pendingForm = form;
      if (confirmMsg) confirmMsg.textContent = form.dataset.confirm;
      if (confirmModal) confirmModal.classList.add("open");
    }
  });

  if (confirmOk) {
    confirmOk.addEventListener("click", () => {
      if (pendingForm) {
        pendingForm.dataset.confirmed = "1";
        confirmModal.classList.remove("open");
        pendingForm.submit();
        pendingForm = null;
      }
    });
  }

  // Category filtering by Transaction Type (income vs expense)
  document.querySelectorAll("select[data-tx-type-select]").forEach((typeSel) => {
    const targetId = typeSel.getAttribute("data-tx-type-select");
    const catSel = document.getElementById(targetId);
    if (!catSel) return;

    function syncCategories() {
      const selectedType = typeSel.value;
      let firstVisible = null;
      Array.from(catSel.options).forEach((opt) => {
        const ctype = opt.getAttribute("data-type");
        if (!ctype || ctype === selectedType) {
          opt.hidden = false;
          opt.disabled = false;
          if (!firstVisible) firstVisible = opt;
        } else {
          opt.hidden = true;
          opt.disabled = true;
        }
      });
      if (catSel.selectedOptions[0]?.disabled && firstVisible) {
        catSel.value = firstVisible.value;
      }
    }
    typeSel.addEventListener("change", syncCategories);
    syncCategories();
  });

  // Receipt Dropzone (PDF & Image preview before upload)
  document.querySelectorAll("[data-receipt-dropzone]").forEach((zone) => {
    const input = zone.querySelector('input[type="file"]');
    const preview = zone.parentElement.querySelector("[data-receipt-preview]");
    if (!input) return;

    zone.addEventListener("click", () => input.click());
    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      zone.classList.add("dragover");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      zone.classList.remove("dragover");
      if (e.dataTransfer.files.length) {
        input.files = e.dataTransfer.files;
        renderFiles();
      }
    });
    input.addEventListener("change", renderFiles);

    function renderFiles() {
      if (!preview) return;
      preview.innerHTML = "";
      Array.from(input.files || []).forEach((f) => {
        const chip = document.createElement("span");
        chip.className = "receipt-chip";
        const sizeKB = Math.max(1, Math.round(f.size / 1024));
        const icon = f.type === "application/pdf" ? "📄 PDF" : "🖼️ Image";
        chip.textContent = `${icon}: ${f.name} (${sizeKB} KB)`;
        preview.appendChild(chip);
      });
    }
  });

  // Duplicate check in Quick-Add Transaction Modal
  const quickForm = document.getElementById("quick-add-tx-form");
  const dupBanner = document.getElementById("quick-dup-warning");
  if (quickForm && dupBanner) {
    const watchFields = ["tx_date", "tx_type", "amount", "category_id", "description"];
    let timer = null;
    watchFields.forEach((name) => {
      const el = quickForm.elements[name];
      if (!el) return;
      el.addEventListener("change", scheduleDupCheck);
      el.addEventListener("blur", scheduleDupCheck);
    });

    function scheduleDupCheck() {
      clearTimeout(timer);
      timer = setTimeout(runDupCheck, 250);
    }

    async function runDupCheck() {
      const amt = quickForm.elements["amount"]?.value;
      if (!amt) {
        dupBanner.style.display = "none";
        return;
      }
      try {
        const res = await fetch("/transactions/api/check-duplicate", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({
            tx_date: quickForm.elements["tx_date"]?.value,
            tx_type: quickForm.elements["tx_type"]?.value,
            amount: amt,
            category_id: quickForm.elements["category_id"]?.value,
            description: quickForm.elements["description"]?.value,
          }),
        });
        const data = await res.json();
        if (data.is_duplicate) {
          dupBanner.style.display = "block";
        } else {
          dupBanner.style.display = "none";
        }
      } catch (e) {
        dupBanner.style.display = "none";
      }
    }
  }
})();
