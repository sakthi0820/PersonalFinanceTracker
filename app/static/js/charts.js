/* Chart.js helper utilities with bespoke Mercury/Linear palette and INR tooltips */

window.PFMCharts = (function () {
  "use strict";

  function themePalette() {
    const isDark = document.documentElement.getAttribute("data-theme") !== "light";
    return {
      text: isDark ? "#9ca3af" : "#4b5563",
      grid: isDark ? "rgba(255, 255, 255, 0.06)" : "rgba(17, 24, 39, 0.06)",
      surface: isDark ? "#13161d" : "#ffffff",
      barIncome: isDark ? "rgba(16, 185, 129, 0.85)" : "rgba(5, 150, 105, 0.85)",
      barExpense: isDark ? "rgba(244, 63, 94, 0.78)" : "rgba(220, 38, 38, 0.78)",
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
            label: "Income",
            data: incomeData,
            backgroundColor: p.barIncome,
            borderRadius: 5,
            barPercentage: 0.65,
          },
          {
            label: "Expenses",
            data: expenseData,
            backgroundColor: p.barExpense,
            borderRadius: 5,
            barPercentage: 0.65,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: p.text, boxWidth: 10, usePointStyle: true, pointStyle: "circle" } },
          tooltip: {
            callbacks: {
              label: (item) => `${item.dataset.label}: ${formatINRTooltip(item.parsed.y)}`,
            },
          },
        },
        scales: {
          x: { ticks: { color: p.text, font: { size: 11 } }, grid: { display: false } },
          y: {
            beginAtZero: true,
            ticks: {
              color: p.text,
              font: { size: 11 },
              callback: (v) => "₹" + Number(v).toLocaleString("en-IN"),
            },
            grid: { color: p.grid },
            border: { display: false },
          },
        },
      },
    });
  }

  function renderLineTrendChart(canvasId, labels, values, labelName = "Expense", color = "#10b981") {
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
            backgroundColor: color + "1F",
            borderWidth: 2,
            fill: true,
            tension: 0.32,
            pointRadius: 3.5,
            pointHoverRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: p.text, boxWidth: 10, usePointStyle: true, pointStyle: "circle" } },
          tooltip: {
            callbacks: {
              label: (item) => `${item.dataset.label}: ${formatINRTooltip(item.parsed.y)}`,
            },
          },
        },
        scales: {
          x: { ticks: { color: p.text, font: { size: 11 } }, grid: { display: false } },
          y: {
            beginAtZero: true,
            ticks: {
              color: p.text,
              font: { size: 11 },
              callback: (v) => "₹" + Number(v).toLocaleString("en-IN"),
            },
            grid: { color: p.grid },
            border: { display: false },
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
        cutout: "72%",
        plugins: {
          legend: { display: false },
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
