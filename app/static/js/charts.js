/* Chart.js helper utilities with theme-aware colors and INR tooltips */

window.PFMCharts = (function () {
  "use strict";

  function themePalette() {
    const isDark = document.documentElement.getAttribute("data-theme") !== "light";
    return {
      text: isDark ? "#94a3b8" : "#475569",
      grid: isDark ? "rgba(148, 163, 184, 0.12)" : "rgba(15, 23, 42, 0.08)",
      surface: isDark ? "#131c2e" : "#ffffff",
    };
  }

  function formatINRTooltip(val) {
    try {
      return "₹" + Number(val).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    } catch (e) {
      return "₹" + val;
    }
  }

  function renderIncomeExpenseChart(canvasId, labels, incomeData, expenseData) {
    const ctx = document.getElementById(canvasId);
    if (!ctx || typeof Chart === "undefined") return null;
    const p = themePalette();
    return new Chart(ctx, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [
          {
            label: "Income (₹)",
            data: incomeData,
            backgroundColor: "rgba(16, 185, 129, 0.85)",
            borderRadius: 6,
          },
          {
            label: "Expenses (₹)",
            data: expenseData,
            backgroundColor: "rgba(239, 68, 68, 0.82)",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: p.text } },
          tooltip: {
            callbacks: {
              label: (item) => `${item.dataset.label}: ${formatINRTooltip(item.parsed.y)}`,
            },
          },
        },
        scales: {
          x: { ticks: { color: p.text }, grid: { display: false } },
          y: {
            beginAtZero: true,
            ticks: {
              color: p.text,
              callback: (v) => "₹" + Number(v).toLocaleString("en-IN"),
            },
            grid: { color: p.grid },
          },
        },
      },
    });
  }

  function renderLineTrendChart(canvasId, labels, values, labelName = "Expense (₹)", color = "#6366f1") {
    const ctx = document.getElementById(canvasId);
    if (!ctx || typeof Chart === "undefined") return null;
    const p = themePalette();
    return new Chart(ctx, {
      type: "line",
      data: {
        labels: labels,
        datasets: [
          {
            label: labelName,
            data: values,
            borderColor: color,
            backgroundColor: color + "26",
            fill: true,
            tension: 0.32,
            pointRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: p.text } },
          tooltip: {
            callbacks: {
              label: (item) => `${item.dataset.label}: ${formatINRTooltip(item.parsed.y)}`,
            },
          },
        },
        scales: {
          x: { ticks: { color: p.text }, grid: { display: false } },
          y: {
            beginAtZero: true,
            ticks: {
              color: p.text,
              callback: (v) => "₹" + Number(v).toLocaleString("en-IN"),
            },
            grid: { color: p.grid },
          },
        },
      },
    });
  }

  function renderDoughnutChart(canvasId, labels, values, colors) {
    const ctx = document.getElementById(canvasId);
    if (!ctx || typeof Chart === "undefined") return null;
    const p = themePalette();
    return new Chart(ctx, {
      type: "doughnut",
      data: {
        labels: labels,
        datasets: [
          {
            data: values,
            backgroundColor: colors,
            borderColor: p.surface,
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "66%",
        plugins: {
          legend: {
            position: "bottom",
            labels: { color: p.text, boxWidth: 12, padding: 12 },
          },
          tooltip: {
            callbacks: {
              label: (item) => `${item.label}: ${formatINRTooltip(item.parsed)}`,
            },
          },
        },
      },
    });
  }

  return {
    renderIncomeExpenseChart,
    renderLineTrendChart,
    renderDoughnutChart,
  };
})();
