const apiUrl = window.location.origin;
const appShell = document.getElementById("appShell");

if (appShell) {
  const PAGE_META = {
    dashboard: ["Operations overview", "Dashboard"],
    "live-inspection": ["Inspection station", "Live inspection"],
    "batch-monitor": ["Production periods", "Batch monitor"],
    "spc-analytics": ["Statistical process control", "SPC analytics"],
    "inspection-history": ["Records", "Inspection history"],
    "vision-camera": ["Vision system", "Vision & camera"],
    "sorting-conveyor": ["Material handling", "Sorting & conveyor"],
    "hardware-status": ["Integration", "Hardware status"],
    "ros-status": ["Integration", "ROS 2 status"],
    "calibration-settings": ["Measurement setup", "Calibration & settings"],
  };

  const NUMBER_FORMAT = new Intl.NumberFormat("en-US");
  const chartInstances = {};
  const state = {
    summary: null,
    monthly: null,
    weekly: null,
    calibration: null,
    hardware: null,
    line: null,
    historyFilter: "",
    simulationMode: true,
  };
  const spcSpec = {
    target: null,
    tolerance: null,
    calibrated: false,
  };

  function byId(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    const element = byId(id);
    if (element) element.textContent = value;
  }

  function setTone(id, tone, text) {
    const element = byId(id);
    if (!element) return;
    element.dataset.tone = tone;
    if (text !== undefined) element.textContent = text;
  }

  function setClasses(element, classes) {
    if (!element) return;
    element.classList.remove("is-good", "is-bad", "is-warning", "is-running");
    if (classes) element.classList.add(classes);
  }

  function formatNumber(value) {
    const number = Number(value);
    return Number.isFinite(number) ? NUMBER_FORMAT.format(number) : "0";
  }

  function formatPercent(value) {
    const number = Number(value);
    return Number.isFinite(number) ? `${number.toFixed(1)}%` : "0.0%";
  }

  function formatDecimal(value, digits = 2, fallback = "—") {
    const number = Number(value);
    return Number.isFinite(number) ? number.toFixed(digits) : fallback;
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function monthLabel(value) {
    const [year, month] = String(value).split("-");
    const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const index = Number(month) - 1;
    return `${names[index] || month} ${year}`;
  }

  function weekLabel(value) {
    const [year, week] = String(value).split("-W");
    return `W${week} ${year}`;
  }

  function statusTone(status) {
    if (status === "PASS") return "good";
    if (status === "REJECT") return "bad";
    return "warning";
  }

  function showToast(message, isError = true) {
    const toastEl = byId("errorToast");
    if (!toastEl) {
      if (isError) console.error(message);
      return;
    }
    const body = toastEl.querySelector(".toast-body");
    const title = toastEl.querySelector(".toast-header strong");
    const icon = toastEl.querySelector(".toast-header i");
    if (body) body.textContent = message;
    if (title) title.textContent = isError ? "System notice" : "Action complete";
    if (icon) {
      icon.className = isError
        ? "fa-solid fa-circle-exclamation"
        : "fa-solid fa-circle-check";
      icon.style.color = isError ? "var(--reject)" : "var(--pass)";
    }
    if (window.bootstrap && bootstrap.Toast) {
      bootstrap.Toast.getOrCreateInstance(toastEl).show();
    }
  }

  function chartTheme() {
    const styles = getComputedStyle(document.documentElement);
    return {
      text: styles.getPropertyValue("--text-soft").trim() || "#b8c4d2",
      muted: styles.getPropertyValue("--muted").trim() || "#7f91a5",
      border: styles.getPropertyValue("--border").trim() || "#223244",
      grid: styles.getPropertyValue("--border").trim() || "rgba(255,255,255,.08)",
      surface: styles.getPropertyValue("--surface").trim() || "#111c27",
      pass: styles.getPropertyValue("--pass").trim() || "#33d69f",
      reject: styles.getPropertyValue("--reject").trim() || "#ff6565",
      invalid: styles.getPropertyValue("--invalid").trim() || "#b6a3ff",
      accent: styles.getPropertyValue("--accent").trim() || "#5b9dff",
      warning: styles.getPropertyValue("--warning").trim() || "#f2b84b",
    };
  }

  function baseScales(theme) {
    return {
      x: {
        grid: { display: false },
        ticks: { color: theme.muted, font: { size: 10 } },
      },
      y: {
        beginAtZero: true,
        grid: { color: theme.grid, drawBorder: false },
        ticks: { color: theme.muted, font: { size: 10 }, precision: 0 },
      },
    };
  }

  function lineOptions(theme) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          position: "top",
          align: "end",
          labels: {
            color: theme.text,
            usePointStyle: true,
            pointStyle: "rectRounded",
            boxWidth: 8,
            boxHeight: 8,
            padding: 15,
            font: { size: 10 },
          },
        },
        tooltip: {
          backgroundColor: theme.surface,
          borderColor: theme.border,
          borderWidth: 1,
          titleColor: theme.text,
          bodyColor: theme.text,
        },
      },
      scales: baseScales(theme),
    };
  }

  function barOptions(theme) {
    const options = lineOptions(theme);
    options.scales = {
      x: {
        grid: { display: false },
        ticks: { color: theme.muted, font: { size: 10 } },
      },
      y: {
        beginAtZero: true,
        grid: { color: theme.grid, drawBorder: false },
        ticks: { color: theme.muted, font: { size: 10 }, precision: 0 },
      },
    };
    options.plugins.legend.position = "top";
    return options;
  }

  const spcLimitPlugin = {
    id: "spcSpecLines",
    afterDraw(chart) {
      if (!Number.isFinite(spcSpec.target) || !chart.chartArea || !chart.scales.y) return;
      const { ctx, chartArea, scales } = chart;
      const theme = chartTheme();
      const tolerance = Number.isFinite(spcSpec.tolerance) ? spcSpec.tolerance : 0;
      const lines = [
        { value: spcSpec.target + tolerance, color: theme.warning, label: "USL" },
        { value: spcSpec.target, color: theme.accent, label: "CL" },
        { value: spcSpec.target - tolerance, color: theme.warning, label: "LSL" },
      ];
      ctx.save();
      ctx.font = "600 9px Inter, sans-serif";
      ctx.textAlign = "left";
      for (const line of lines) {
        const y = scales.y.getPixelForValue(line.value);
        if (!Number.isFinite(y) || y < chartArea.top || y > chartArea.bottom) continue;
        ctx.beginPath();
        ctx.setLineDash(line.label === "CL" ? [] : [4, 4]);
        ctx.strokeStyle = line.color;
        ctx.globalAlpha = line.label === "CL" ? 0.62 : 0.4;
        ctx.lineWidth = 1;
        ctx.moveTo(chartArea.left, y);
        ctx.lineTo(chartArea.right, y);
        ctx.stroke();
        ctx.globalAlpha = 0.85;
        ctx.fillStyle = line.color;
        ctx.fillText(line.label, chartArea.left + 5, y - 4);
      }
      ctx.restore();
    },
  };

  function initCharts() {
    if (typeof Chart === "undefined") {
      document.querySelectorAll(".chart-empty").forEach((element) => element.classList.add("is-visible"));
      return;
    }

    const theme = chartTheme();
    Chart.defaults.font.family = "Inter, Segoe UI, sans-serif";
    Chart.defaults.color = theme.muted;

    const lineCanvas = byId("lineChart");
    if (lineCanvas) {
      chartInstances.line = new Chart(lineCanvas, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              label: "PASS",
              data: [],
              borderColor: theme.pass,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2.5,
              pointHoverRadius: 4,
              tension: 0.32,
            },
            {
              label: "REJECT",
              data: [],
              borderColor: theme.reject,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2.5,
              pointHoverRadius: 4,
              tension: 0.32,
            },
            {
              label: "INVALID",
              data: [],
              borderColor: theme.invalid,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2.5,
              pointHoverRadius: 4,
              tension: 0.32,
            },
          ],
        },
        options: lineOptions(theme),
      });
    }

    const pieCanvas = byId("pieChart");
    if (pieCanvas) {
      chartInstances.pie = new Chart(pieCanvas, {
        type: "doughnut",
        data: {
          labels: ["PASS", "REJECT", "INVALID"],
          datasets: [
            {
              data: [0, 0, 0],
              backgroundColor: [theme.pass, theme.reject, theme.invalid],
              borderWidth: 0,
              hoverOffset: 3,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "70%",
          plugins: {
            legend: {
              position: "bottom",
              labels: {
                color: theme.text,
                usePointStyle: true,
                pointStyle: "rectRounded",
                boxWidth: 8,
                boxHeight: 8,
                padding: 15,
                font: { size: 10 },
              },
            },
            tooltip: {
              backgroundColor: theme.surface,
              borderColor: theme.border,
              borderWidth: 1,
              titleColor: theme.text,
              bodyColor: theme.text,
              callbacks: {
                label(context) {
                  const values = context.dataset.data;
                  const total = values.reduce((sum, item) => sum + Number(item || 0), 0);
                  const value = Number(context.raw || 0);
                  const percent = total ? ((value / total) * 100).toFixed(1) : "0.0";
                  return `${context.label}: ${formatNumber(value)} (${percent}%)`;
                },
              },
            },
          },
        },
      });
    }

    const barCanvas = byId("barChart");
    if (barCanvas) {
      chartInstances.bar = new Chart(barCanvas, {
        type: "bar",
        data: {
          labels: [],
          datasets: [
            {
              label: "PASS",
              data: [],
              backgroundColor: theme.pass,
              borderRadius: 4,
              maxBarThickness: 24,
            },
            {
              label: "REJECT",
              data: [],
              backgroundColor: theme.reject,
              borderRadius: 4,
              maxBarThickness: 24,
            },
            {
              label: "INVALID",
              data: [],
              backgroundColor: theme.invalid,
              borderRadius: 4,
              maxBarThickness: 24,
            },
          ],
        },
        options: barOptions(theme),
      });
    }

    const batchTrendCanvas = byId("batchTrendChart");
    if (batchTrendCanvas) {
      chartInstances.batchTrend = new Chart(batchTrendCanvas, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              label: "PASS",
              data: [],
              borderColor: theme.pass,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2,
              tension: 0.3,
            },
            {
              label: "REJECT",
              data: [],
              borderColor: theme.reject,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2,
              tension: 0.3,
            },
            {
              label: "INVALID",
              data: [],
              borderColor: theme.invalid,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2,
              tension: 0.3,
            },
          ],
        },
        options: lineOptions(theme),
      });
    }

    const xbarCanvas = byId("spcXbarChart");
    if (xbarCanvas) {
      chartInstances.spcXbar = new Chart(xbarCanvas, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              label: "Subgroup mean",
              data: [],
              borderColor: theme.accent,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2.5,
              tension: 0.25,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          animation: false,
          plugins: { legend: { display: false } },
          scales: baseScales(theme),
        },
        plugins: [spcLimitPlugin],
      });
    }

    const rangeCanvas = byId("spcRangeChart");
    if (rangeCanvas) {
      chartInstances.spcRange = new Chart(rangeCanvas, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              label: "Subgroup range",
              data: [],
              borderColor: theme.warning,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2.5,
              tension: 0.25,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          animation: false,
          plugins: { legend: { display: false } },
          scales: baseScales(theme),
        },
      });
    }

    const dashboardSpcCanvas = byId("spcDashboardChart");
    if (dashboardSpcCanvas) {
      const dashboardSpcOptions = lineOptions(theme);
      dashboardSpcOptions.animation = false;
      dashboardSpcOptions.plugins.legend.position = "bottom";
      dashboardSpcOptions.scales.y1 = {
        position: "right",
        beginAtZero: true,
        grid: { display: false },
        ticks: { color: theme.muted, font: { size: 10 } },
      };
      chartInstances.spcDashboard = new Chart(dashboardSpcCanvas, {
        type: "line",
        data: {
          labels: [],
          datasets: [
            {
              label: "X-bar (mean)",
              data: [],
              yAxisID: "y",
              borderColor: theme.accent,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2.5,
              tension: 0.25,
            },
            {
              label: "R (range)",
              data: [],
              yAxisID: "y1",
              borderColor: theme.warning,
              backgroundColor: "transparent",
              borderWidth: 2,
              pointRadius: 2.5,
              tension: 0.25,
            },
          ],
        },
        options: dashboardSpcOptions,
        plugins: [spcLimitPlugin],
      });
    }
  }


  function refreshChartTheme() {
    if (typeof Chart === "undefined") return;
    const theme = chartTheme();
    Chart.defaults.color = theme.muted;
    Object.values(chartInstances).forEach((chart) => {
      if (!chart) return;
      if (chart.options.scales) {
        Object.values(chart.options.scales).forEach((axis) => {
          if (axis.grid) axis.grid.color = theme.grid;
          if (axis.ticks) axis.ticks.color = theme.muted;
        });
      }
      if (chart.options.plugins?.legend?.labels) {
        chart.options.plugins.legend.labels.color = theme.text;
      }
      if (chart.options.plugins?.tooltip) {
        chart.options.plugins.tooltip.backgroundColor = theme.surface;
        chart.options.plugins.tooltip.borderColor = theme.border;
        chart.options.plugins.tooltip.titleColor = theme.text;
        chart.options.plugins.tooltip.bodyColor = theme.text;
      }
      const palette = { PASS: theme.pass, REJECT: theme.reject, INVALID: theme.invalid };
      chart.data.datasets?.forEach((dataset) => {
        const label = String(dataset.label || "").toUpperCase();
        if (chart.config.type === "bar" && palette[label]) dataset.backgroundColor = palette[label];
        if (chart.config.type === "line" && palette[label]) dataset.borderColor = palette[label];
        if (label === "SUBGROUP MEAN") dataset.borderColor = theme.accent;
        if (label === "SUBGROUP RANGE") dataset.borderColor = theme.warning;
      });
      if (chart.config.type === "doughnut") {
        chart.data.datasets[0].backgroundColor = [theme.pass, theme.reject, theme.invalid];
      }
      chart.update();
    });
  }

  function toggleEmpty(id, empty) {
    const element = byId(id);
    if (element) element.classList.toggle("is-visible", Boolean(empty));
  }

  function resizeVisibleCharts() {
    Object.values(chartInstances).forEach((chart) => {
      if (chart && chart.canvas && chart.canvas.offsetParent !== null) chart.resize();
    });
  }

  function navigate(page, updateHash = true) {
    if (!PAGE_META[page]) page = "dashboard";
    document.querySelectorAll(".app-page").forEach((section) => {
      section.classList.toggle("active", section.dataset.page === page);
    });
    document.querySelectorAll("[data-page-target]").forEach((link) => {
      const active = link.dataset.pageTarget === page;
      link.classList.toggle("active", active);
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    const meta = PAGE_META[page];
    setText("pageEyebrow", meta[0]);
    setText("pageTitle", meta[1]);
    if (updateHash && window.location.hash !== `#${page}`) {
      history.replaceState(null, "", `#${page}`);
    }
    appShell.classList.remove("sidebar-open");
    document.body.classList.remove("nav-open");
    window.scrollTo({ top: 0, behavior: "auto" });
    requestAnimationFrame(resizeVisibleCharts);
  }

  function initNavigation() {
    document.querySelectorAll("[data-page-target], [data-page-link]").forEach((link) => {
      link.addEventListener("click", (event) => {
        event.preventDefault();
        navigate(link.dataset.pageTarget || link.dataset.pageLink);
      });
    });
    const initial = window.location.hash.replace("#", "");
    navigate(PAGE_META[initial] ? initial : "dashboard", false);
    window.addEventListener("hashchange", () => {
      const page = window.location.hash.replace("#", "");
      navigate(PAGE_META[page] ? page : "dashboard", false);
    });
  }

  function initSidebar() {
    const collapse = byId("btnCollapse");
    const icon = byId("sidebarCollapseIcon");
    const mobileMenu = byId("mobileMenuBtn");
    const saved = localStorage.getItem("sidebarState");
    if (saved === "collapsed") appShell.classList.add("sidebar-collapsed");
    if (icon) {
      icon.className = appShell.classList.contains("sidebar-collapsed")
        ? "fa-solid fa-angles-right"
        : "fa-solid fa-angles-left";
    }

    collapse?.addEventListener("click", () => {
      appShell.classList.toggle("sidebar-collapsed");
      const collapsed = appShell.classList.contains("sidebar-collapsed");
      localStorage.setItem("sidebarState", collapsed ? "collapsed" : "expanded");
      if (icon) {
        icon.className = collapsed
          ? "fa-solid fa-angles-right"
          : "fa-solid fa-angles-left";
      }
      setTimeout(resizeVisibleCharts, 200);
    });

    mobileMenu?.addEventListener("click", () => {
      appShell.classList.toggle("sidebar-open");
      document.body.classList.toggle("nav-open", appShell.classList.contains("sidebar-open"));
    });

    document.querySelectorAll("[data-sidebar-close]").forEach((backdrop) => {
      backdrop.addEventListener("click", () => {
        appShell.classList.remove("sidebar-open");
        document.body.classList.remove("nav-open");
      });
    });

    document.querySelectorAll("[data-page-target]").forEach((link) => {
      link.addEventListener("click", () => {
        appShell.classList.remove("sidebar-open");
        document.body.classList.remove("nav-open");
      });
    });
  }

  function setTheme(theme) {
    const next = theme === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("theme", next);
    const icon = byId("themeIcon");
    if (icon) icon.className = next === "dark" ? "fa-solid fa-moon" : "fa-solid fa-sun";
    refreshChartTheme();
  }

  function initTheme() {
    setTheme(localStorage.getItem("theme") || "dark");
    byId("themeToggleBtn")?.addEventListener("click", () => {
      setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
    });
  }

  function updateClock() {
    const now = new Date();
    setText(
      "headerClock",
      now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false })
    );
  }

  function initClock() {
    updateClock();
    setInterval(updateClock, 1000);
  }

  function initVideoFrames() {
    document.querySelectorAll(".video-frame img").forEach((image) => {
      const frame = image.closest(".video-frame");
      const markLoaded = () => {
        if (image.naturalWidth > 0) frame?.classList.add("has-feed");
      };
      image.addEventListener("load", markLoaded);
      image.addEventListener("error", () => frame?.classList.remove("has-feed"));
      if (image.complete) markLoaded();
    });
  }

  function updateSummaryUI() {
    const summary = state.summary || {};
    const total = Number(summary.total || 0);
    const pass = Number(summary.pass || 0);
    const reject = Number(summary.reject || 0);
    const invalid = Number(summary.invalid || 0);
    const passRate = Number(summary.pass_rate ?? (total ? (pass / total) * 100 : 0));
    const rejectRate = Number(summary.reject_rate ?? (total ? (reject / total) * 100 : 0));
    const invalidRate = total ? (invalid / total) * 100 : 0;

    setText("TotalBoxes", formatNumber(total));
    setText("PassCount", formatNumber(pass));
    setText("RejectCount", formatNumber(reject));
    setText("InvalidCount", formatNumber(invalid));
    setText("totalMeta", total ? "Across all recorded production" : "Awaiting inspection records");
    setText("passMeta", `${formatPercent(passRate)} yield`);
    setText("rejectMeta", `${formatPercent(rejectRate)} reject rate`);
    setText("invalidMeta", `${formatPercent(invalidRate)} invalid rate`);

    setText("batchTotal", formatNumber(total));
    setText("batchPass", formatNumber(pass));
    setText("batchReject", formatNumber(reject));
    setText("batchInvalid", formatNumber(invalid));
    setText("batchPassRate", `${formatPercent(passRate)} of total`);
    setText("batchRejectRate", `${formatPercent(rejectRate)} of total`);
    setText("batchInvalidRate", `${formatPercent(invalidRate)} of total`);
    setText("batchLegendPass", formatNumber(pass));
    setText("batchLegendReject", formatNumber(reject));
    setText("batchLegendInvalid", formatNumber(invalid));

    const passBar = byId("batchPassBar");
    const rejectBar = byId("batchRejectBar");
    const invalidBar = byId("batchInvalidBar");
    if (passBar) passBar.style.width = total ? `${(pass / total) * 100}%` : "0%";
    if (rejectBar) rejectBar.style.width = total ? `${(reject / total) * 100}%` : "0%";
    if (invalidBar) invalidBar.style.width = total ? `${(invalid / total) * 100}%` : "0%";

    const theme = chartTheme();
    if (chartInstances.pie) {
      chartInstances.pie.data.datasets[0].data = [pass, reject, invalid];
      chartInstances.pie.data.datasets[0].backgroundColor = [theme.pass, theme.reject, theme.invalid];
      chartInstances.pie.update();
    }
    toggleEmpty("pieEmpty", total === 0);
  }

  async function fetchSummary() {
    try {
      const response = await fetch(`${apiUrl}/api/stats/summary`, { cache: "no-store" });
      if (!response.ok) throw new Error("Summary request failed");
      state.summary = await response.json();
      updateSummaryUI();
    } catch (error) {
      console.error("Summary fetch failed:", error);
    }
  }

  function updateMonthlyCharts() {
    const monthly = state.monthly || { months: [], pass: [], reject: [], invalid: [] };
    const labels = (monthly.months || []).map(monthLabel);
    const pass = monthly.pass || [];
    const reject = monthly.reject || [];
    const invalid = monthly.invalid || [];
    const hasData = labels.length > 0 && [...pass, ...reject, ...invalid].some((value) => Number(value) > 0);
    const theme = chartTheme();

    if (chartInstances.bar) {
      chartInstances.bar.data.labels = labels;
      chartInstances.bar.data.datasets[0].data = pass;
      chartInstances.bar.data.datasets[1].data = reject;
      chartInstances.bar.data.datasets[2].data = invalid;
      chartInstances.bar.data.datasets[0].backgroundColor = theme.pass;
      chartInstances.bar.data.datasets[1].backgroundColor = theme.reject;
      chartInstances.bar.data.datasets[2].backgroundColor = theme.invalid;
      chartInstances.bar.update();
    }
    toggleEmpty("monthlyEmpty", !hasData);
    renderHistoryTable();
  }

  async function fetchMonthly() {
    try {
      const response = await fetch(`${apiUrl}/api/stats/monthly`, { cache: "no-store" });
      if (!response.ok) throw new Error("Monthly request failed");
      state.monthly = await response.json();
      updateMonthlyCharts();
    } catch (error) {
      console.error("Monthly fetch failed:", error);
    }
  }

  function updateWeeklyCharts() {
    const weekly = state.weekly || { weeks: [], pass: [], reject: [], invalid: [] };
    const labels = (weekly.weeks || []).map(weekLabel);
    const pass = weekly.pass || [];
    const reject = weekly.reject || [];
    const invalid = weekly.invalid || [];
    const hasData = labels.length > 0 && [...pass, ...reject, ...invalid].some((value) => Number(value) > 0);
    const theme = chartTheme();

    if (chartInstances.line) {
      chartInstances.line.data.labels = labels;
      chartInstances.line.data.datasets[0].data = pass;
      chartInstances.line.data.datasets[1].data = reject;
      chartInstances.line.data.datasets[2].data = invalid;
      chartInstances.line.data.datasets[0].borderColor = theme.pass;
      chartInstances.line.data.datasets[1].borderColor = theme.reject;
      chartInstances.line.data.datasets[2].borderColor = theme.invalid;
      chartInstances.line.update();
    }
    if (chartInstances.batchTrend) {
      chartInstances.batchTrend.data.labels = labels;
      chartInstances.batchTrend.data.datasets[0].data = pass;
      chartInstances.batchTrend.data.datasets[1].data = reject;
      chartInstances.batchTrend.data.datasets[2].data = invalid;
      chartInstances.batchTrend.data.datasets[0].borderColor = theme.pass;
      chartInstances.batchTrend.data.datasets[1].borderColor = theme.reject;
      chartInstances.batchTrend.data.datasets[2].borderColor = theme.invalid;
      chartInstances.batchTrend.update();
    }
    toggleEmpty("weeklyEmpty", !hasData);
    toggleEmpty("batchTrendEmpty", !hasData);
  }

  async function fetchWeekly() {
    try {
      const response = await fetch(`${apiUrl}/api/stats/weekly`, { cache: "no-store" });
      if (!response.ok) throw new Error("Weekly request failed");
      state.weekly = await response.json();
      updateWeeklyCharts();
    } catch (error) {
      console.error("Weekly fetch failed:", error);
    }
  }

  function renderHistoryTable() {
    const body = byId("historyTableBody");
    if (!body) return;
    const monthly = state.monthly || { months: [], pass: [], reject: [], invalid: [] };
    const filter = state.historyFilter.trim().toLowerCase();
    const rows = (monthly.months || [])
      .map((month, index) => {
        const pass = Number((monthly.pass || [])[index] || 0);
        const reject = Number((monthly.reject || [])[index] || 0);
        const invalid = Number((monthly.invalid || [])[index] || 0);
        const total = pass + reject + invalid;
        return {
          month,
          label: monthLabel(month),
          pass,
          reject,
          invalid,
          total,
          rate: total ? (pass / total) * 100 : 0,
        };
      })
      .filter((row) => !filter || row.label.toLowerCase().includes(filter) || row.month.toLowerCase().includes(filter));

    if (!rows.length) {
      body.innerHTML = `<tr><td colspan="6" class="table-empty">${
        monthly.months?.length ? "No production periods match this filter." : "No production history recorded."
      }</td></tr>`;
      return;
    }

    body.innerHTML = rows
      .reverse()
      .map(
        (row) => `
          <tr>
            <td>${escapeHtml(row.label)}</td>
            <td class="numeric">${formatNumber(row.total)}</td>
            <td class="numeric">${formatNumber(row.pass)}</td>
            <td class="numeric">${formatNumber(row.reject)}</td>
            <td class="numeric">${formatNumber(row.invalid)}</td>
            <td class="numeric">${formatPercent(row.rate)}</td>
          </tr>`
      )
      .join("");
  }

  function updateSpcCharts() {
    const target = Number(spcSpec.target);
    const tolerance = Number(spcSpec.tolerance);
    const hasSpec = Number.isFinite(target) && target > 0;
    const span = hasSpec ? Math.max(tolerance * 4, target * 0.12) : 1;
    const rangeMin = hasSpec ? Math.max(0, target - span) : 0;
    const rangeMax = hasSpec ? target + span : 1;
    const theme = chartTheme();

    Object.entries(chartInstances).forEach(([key, chart]) => {
      if (!key.startsWith("spc") || !chart) return;
      if (!chart.options.scales?.y) return;
      chart.options.scales.y.min = rangeMin;
      chart.options.scales.y.max = rangeMax;
      chart.options.scales.y.grid.color = theme.grid;
      chart.options.scales.y.ticks.color = theme.muted;
      if (chart.options.scales.y1) {
        chart.options.scales.y1.grid.color = theme.grid;
        chart.options.scales.y1.ticks.color = theme.muted;
      }
      if (key === "spcXbar") chart.data.datasets[0].borderColor = theme.accent;
      if (key === "spcRange") chart.data.datasets[0].borderColor = theme.warning;
      if (key === "spcDashboard" && chart.data.datasets[1]) {
        chart.data.datasets[0].borderColor = theme.accent;
        chart.data.datasets[1].borderColor = theme.warning;
      }
      chart.update();
    });
    toggleEmpty("spcXbarEmpty", true);
    toggleEmpty("spcRangeEmpty", true);
    toggleEmpty("spcDashboardEmpty", true);

  }

  function applyCalibrationResponse(data) {
    state.calibration = data || {};
    const config = data?.config || {};
    const runtime = data?.runtime || {};
    const calibrated = Boolean(data?.calibrated);
    const target = Number(config.target_height_mm);
    const tolerance = Number(config.tolerance_mm);
    const scale = Number(config.pixels_per_mm);

    spcSpec.target = Number.isFinite(target) ? target : null;
    spcSpec.tolerance = Number.isFinite(tolerance) ? tolerance : null;
    spcSpec.calibrated = calibrated;

    const fields = {
      targetHeight: config.target_height_mm,
      toleranceMm: config.tolerance_mm,
      pixelsPerMm: config.pixels_per_mm,
      triggerX: config.trigger_x,
      measurementZone: config.measurement_zone_px,
      minConfidence: config.min_confidence,
      minHeightSamples: config.min_height_samples,
      minBoxHeight: config.min_box_height_px,
      maxSampleVariation: config.max_sample_variation,
    };
    Object.entries(fields).forEach(([id, value]) => {
      const input = byId(id);
      if (input && value !== undefined && value !== null) input.value = value;
    });

    const targetText = Number.isFinite(target) ? `${target.toFixed(2)} mm` : "—";
    const toleranceText = Number.isFinite(tolerance) ? `±${tolerance.toFixed(2)} mm` : "—";
    const scaleText = calibrated ? `${scale.toFixed(4)} px/mm` : "Not calibrated";
    const bandText =
      Number.isFinite(target) && Number.isFinite(tolerance)
        ? `${(target - tolerance).toFixed(2)} – ${(target + tolerance).toFixed(2)} mm`
        : "—";

    setText("spcTarget", targetText);
    setText("spcTolerance", toleranceText);
    setText("spcCalibration", calibrated ? "Ready" : "Uncalibrated");
    setText("spcStreamStatus", "Standby");
    setText("visionTarget", targetText);
    setText("visionTolerance", toleranceText);
    setText("visionScale", scaleText);
    setText("visionConfigTarget", targetText);
    setText("visionConfigTolerance", toleranceText);
    setText("visionTriggerX", Number.isFinite(Number(config.trigger_x)) ? `${formatDecimal(config.trigger_x, 0)} px` : "—");
    setText("visionZone", Number.isFinite(Number(config.measurement_zone_px)) ? `${formatDecimal(config.measurement_zone_px, 0)} px` : "—");
    setText("visionConfidence", Number.isFinite(Number(config.min_confidence)) ? formatDecimal(config.min_confidence, 2) : "—");
    setText("visionSamples", Number.isFinite(Number(config.min_height_samples)) ? formatDecimal(config.min_height_samples, 0) : "—");
    setText("calibrationStateDetail", calibrated ? "Calibrated" : "Uncalibrated");
    setText("calibrationScaleDetail", scaleText);
    setText("calibrationReferenceHeight", Number.isFinite(Number(config.reference_height_mm)) && Number(config.reference_height_mm) > 0 ? `${formatDecimal(config.reference_height_mm, 2)} mm` : "Not set");
    setText("calibrationReferencePixels", Number.isFinite(Number(config.reference_height_px)) && Number(config.reference_height_px) > 0 ? `${formatDecimal(config.reference_height_px, 1)} px` : "Not set");
    setText("calibrationBandDetail", bandText);
    setText("calibrationStatusValue", calibrated ? "Ready" : "Not calibrated");
    setText("visionCalibrationStatus", calibrated ? "Ready" : "Uncalibrated");

    const status = byId("calibrationStatus");
    if (status) {
      status.textContent = calibrated
        ? `Calibrated: ${scale.toFixed(4)} px/mm. Millimetre measurements are enabled.`
        : "Uncalibrated: set pixels per mm before relying on millimetre measurements.";
      status.classList.toggle("is-good", calibrated);
      status.classList.toggle("is-warning", !calibrated);
    }

    const pill = byId("calibrationStatusPill");
    if (pill) {
      pill.textContent = calibrated ? "Calibrated" : "Uncalibrated";
      pill.dataset.tone = calibrated ? "good" : "warning";
    }
    const liveCalibrationPill = byId("liveCalibrationPill");
    if (liveCalibrationPill) {
      liveCalibrationPill.textContent = calibrated ? "Calibration ready" : "Calibration needed";
      liveCalibrationPill.dataset.tone = calibrated ? "good" : "warning";
    }
    const dashboardCalibration = byId("calibrationStatusValue");
    if (dashboardCalibration) {
      dashboardCalibration.classList.toggle("is-good", calibrated);
      dashboardCalibration.classList.toggle("is-warning", !calibrated);
    }

    updateVisionRuntime(runtime);
    updateSpcCharts();
  }

  function updateVisionRuntime(runtime = {}) {
    const source = runtime.camera_source || "not_opened";
    const cameraError = runtime.camera_error || "";
    const modelLoaded = Boolean(runtime.model_loaded);
    const modelError = runtime.model_error || "";
    const calibrated = Boolean(runtime.calibrated);
    const selectedIndex = Number(runtime.camera_index ?? state.calibration?.config?.camera_index ?? 0);
    const cameras = Array.isArray(runtime.available_cameras) ? runtime.available_cameras : [];

    const cameraSelect = byId("cameraDeviceSelect");
    if (cameraSelect) {
      const desired = cameras.length ? cameras : [{ index: selectedIndex, label: `Camera ${selectedIndex}` }];
      const signature = desired.map((c) => `${c.index}:${c.label}`).join("|");
      if (cameraSelect.dataset.signature !== signature) {
        cameraSelect.innerHTML = desired
          .map((c) => `<option value="${Number(c.index)}">${escapeHtml(c.label || `Camera ${c.index}`)}</option>`)
          .join("");
        cameraSelect.dataset.signature = signature;
      }
      if (Number(cameraSelect.value) !== selectedIndex) cameraSelect.value = String(selectedIndex);
    }
    const cameraStatus = byId("cameraDeviceStatus");
    if (cameraStatus) {
      cameraStatus.hidden = !cameraError;
      cameraStatus.textContent = cameraError ? `Selected camera unavailable: ${cameraError}` : "";
    }

    setText("visionCameraSource", source);
    setText("visionCameraSourceDetail", source);
    setText("dashboardCameraSource", source === "not_opened" ? "Camera starting" : `${source} source`);
    setText("visionModelStatus", modelLoaded ? "Loaded" : "Not loaded");
    setText("visionModelLoaded", modelLoaded ? "Loaded" : "Not loaded");
    setText("visionCameraState", cameraError ? "Fault" : source === "not_opened" ? "Starting" : source === "switching" ? "Switching" : "Streaming");
    setText("visionCountedProducts", formatNumber(runtime.counted_products || 0));
    setText("cameraStatusValue", cameraError ? "Fault" : source === "not_opened" ? "Starting" : source === "switching" ? "Switching" : "Streaming");
    setText("modelStatusValue", modelLoaded ? "Loaded" : modelError ? "Error" : "Not loaded");

    const cameraPill = byId("visionCameraPill");
    if (cameraPill) {
      cameraPill.textContent = cameraError ? "Camera fault" : "Camera online";
      cameraPill.dataset.tone = cameraError ? "bad" : source === "not_opened" ? "warning" : "good";
    }
    const liveCameraPill = byId("liveCameraPill");
    if (liveCameraPill) {
      liveCameraPill.textContent = cameraError ? "Camera fault" : "Camera online";
      liveCameraPill.dataset.tone = cameraError ? "bad" : source === "not_opened" ? "warning" : "good";
    }
    const modelPill = byId("liveModelPill");
    if (modelPill) {
      modelPill.textContent = modelLoaded ? "Model ready" : "Model unavailable";
      modelPill.dataset.tone = modelLoaded ? "good" : "warning";
    }
    const calibrationPill = byId("liveCalibrationPill");
    if (calibrationPill) {
      calibrationPill.textContent = calibrated ? "Calibration ready" : "Calibration needed";
      calibrationPill.dataset.tone = calibrated ? "good" : "warning";
    }

    const cameraNote = byId("visionCameraError");
    if (cameraNote) {
      cameraNote.hidden = !cameraError;
      cameraNote.textContent = cameraError;
    }
    const modelNote = byId("visionModelError");
    if (modelNote) {
      modelNote.hidden = !modelError;
      modelNote.textContent = modelError;
    }
    const failureNote = byId("visionFailureNote");
    if (failureNote) {
      const failure = [cameraError, modelError].filter(Boolean).join(" · ");
      failureNote.hidden = !failure;
      failureNote.textContent = failure;
    }
  }

  async function fetchCalibration() {
    try {
      const response = await fetch(`${apiUrl}/api/calibration`, { cache: "no-store" });
      if (!response.ok) throw new Error("Calibration request failed");
      applyCalibrationResponse(await response.json());
    } catch (error) {
      console.error("Calibration fetch failed:", error);
    }
  }

  function numberOrNull(id) {
    const input = byId(id);
    if (!input || input.value === "") return null;
    const value = Number(input.value);
    return Number.isFinite(value) ? value : null;
  }

  async function saveCalibrationSettings() {
    const payload = {
      target_height_mm: numberOrNull("targetHeight"),
      tolerance_mm: numberOrNull("toleranceMm"),
      pixels_per_mm: numberOrNull("pixelsPerMm"),
      trigger_x: numberOrNull("triggerX"),
      measurement_zone_px: numberOrNull("measurementZone"),
      min_confidence: numberOrNull("minConfidence"),
      min_height_samples: numberOrNull("minHeightSamples"),
      min_box_height_px: numberOrNull("minBoxHeight"),
      max_sample_variation: numberOrNull("maxSampleVariation"),
    };
    Object.keys(payload).forEach((key) => {
      if (payload[key] === null) delete payload[key];
    });
    if (!Object.keys(payload).length) {
      showToast("Enter at least one calibration value before saving.");
      return;
    }

    try {
      const response = await fetch(`${apiUrl}/api/calibration`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Failed to save calibration");
      applyCalibrationResponse(data);
      showToast("Calibration settings saved.", false);
    } catch (error) {
      console.error("Calibration save failed:", error);
      showToast(error.message || "Failed to save calibration.");
    }
  }

  async function applyCameraSelection() {
    const select = byId("cameraDeviceSelect");
    const status = byId("cameraDeviceStatus");
    if (!select) return;
    const cameraIndex = Number(select.value);
    if (!Number.isInteger(cameraIndex) || cameraIndex < 0) {
      showToast("Select a valid camera device.");
      return;
    }
    if (status) {
      status.hidden = false;
      status.textContent = `Connecting to camera ${cameraIndex}...`;
    }
    try {
      const response = await fetch(`${apiUrl}/api/calibration`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ camera_index: cameraIndex }),
      });
      const data = await response.json();
      applyCalibrationResponse(data);
      if (!response.ok) throw new Error(data.camera_error || data.error || "Failed to open selected camera");
      showToast(`Camera ${cameraIndex} selected.`, false);
    } catch (error) {
      console.error("Camera selection failed:", error);
      if (status) {
        status.hidden = false;
        status.textContent = `Selected camera unavailable: ${error.message || "Unable to open camera"}`;
      }
      showToast(error.message || "Failed to select camera.");
    }
  }

  function updateQueueUI(status) {
    const coordinator = status?.reject_coordinator || {};
    const counters = coordinator.counters || {};
    const queue = Array.isArray(coordinator.queue) ? coordinator.queue : [];
    const depth = Number(coordinator.queue_size || 0);
    const pending = Number(coordinator.pending_entries || 0);

    setText("queueDepth", formatNumber(depth));
    setText("pendingEntries", formatNumber(pending));
    setText("queueDepthLarge", formatNumber(depth));
    setText("pendingEntriesLarge", formatNumber(pending));
    setText("rejectsFired", formatNumber(counters.rejects_fired || 0));
    setText("rejectFailures", formatNumber(counters.reject_failures || 0));
    setText("queueTimeouts", formatNumber(counters.queue_timeouts || 0));
    setText("faultCount", formatNumber(counters.faults || 0));
    setText("faultCountLarge", formatNumber(counters.faults || 0));

    const queuePill = byId("queueStatusPill");
    if (queuePill) {
      queuePill.textContent = `${formatNumber(depth)} queued`;
      queuePill.dataset.tone = depth > 0 ? "info" : "neutral";
    }

    const body = byId("liveQueueBody");
    if (body) {
      if (!queue.length) {
        body.innerHTML = '<tr><td colspan="4" class="table-empty">No queued inspections.</td></tr>';
      } else {
        body.innerHTML = queue
          .slice(0, 8)
          .map((record) => {
            const tone = statusTone(record.status);
            return `<tr>
              <td>${escapeHtml(record.sequence ?? "—")}</td>
              <td>${escapeHtml(record.track_id ?? "—")}</td>
              <td><span class="status-pill" data-tone="${tone}">${escapeHtml(record.status || "INVALID")}</span></td>
              <td>${record.height_mm === null || record.height_mm === undefined ? "—" : `${formatDecimal(record.height_mm, 2)} mm`}</td>
            </tr>`;
          })
          .join("");
      }
    }

    const action = coordinator.last_action;
    const actionText = action
      ? `${String(action.action || "EVENT").replaceAll("_", " ")} · ${new Date(action.timestamp).toLocaleTimeString()}`
      : "No reject event recorded.";
    setText("lastQueueAction", actionText);
    setText("lastActionText", actionText);
  }

  function updateControlState(status) {
    const main = Boolean(status.main);
    const bad = Boolean(status.bad);
    const pusher = Boolean(status.pusher);
    const estop = Boolean(status.estop_active);
    const physical = Boolean(status.physical_estop);
    const latched = Boolean(status.software_estop_latched);
    const connected = Boolean(status.connected);

    const labels = {
      main: main ? "Conveyor running" : "Start conveyor",
      bad: bad ? "Reject lane running" : "Start reject lane",
      pusher: pusher ? "Pusher active" : "Run pusher",
    };

    setText("conveyorControlLabel", labels.main);
    setText("rejectControlLabel", labels.bad);
    setText("pusherControlLabel", labels.pusher);

    document.querySelectorAll('[data-control-action="main"]').forEach((button) => {
      button.classList.toggle("is-running", main);
      button.disabled = estop || !connected;
    });
    document.querySelectorAll('[data-control-action="bad"]').forEach((button) => {
      button.classList.toggle("is-running", bad);
      button.disabled = estop || !connected;
    });
    document.querySelectorAll('[data-control-action="pusher"]').forEach((button) => {
      button.classList.toggle("is-running", pusher);
      button.disabled = estop || !connected;
    });
    document.querySelectorAll("[data-control-label]").forEach((label) => {
      const action = label.dataset.controlLabel;
      if (labels[action]) label.textContent = labels[action];
    });

    document.querySelectorAll('[data-control-action="resume"]').forEach((button) => {
      button.disabled = !latched || physical;
    });

    setText("mainConveyorState", main ? "Running" : "Stopped");
    setText("rejectConveyorState", bad ? "Running" : "Stopped");
    setText("pusherState", pusher ? "Actuating" : "Retracted");
    setText(
      "conveyorSpeedState",
      Number(status.conveyor_speed) ? `${formatNumber(status.conveyor_speed)} / 255` : "Stopped"
    );
    setText("servoAnglePill", `Servo ${formatDecimal(status.servo_angle, 0, "—")}°`);
    const servoPill = byId("servoAnglePill");
    if (servoPill) servoPill.dataset.tone = pusher ? "warning" : "neutral";

    setText("resumeHint", physical ? "Physical E-stop active" : latched ? "Clear software latch" : "No latch to clear");
  }

  function setSafetyState(tone, title, detail) {
    const safety = byId("safetyState");
    if (!safety) return;
    safety.dataset.tone = tone;
    safety.innerHTML = `<i class="fa-solid fa-shield-halved"></i><div><strong>${escapeHtml(title)}</strong><span>${escapeHtml(detail)}</span></div>`;
  }

  function updateLineUI(status) {
    state.line = status;
    const estop = Boolean(status.estop_active);
    const physical = Boolean(status.physical_estop);
    const connected = Boolean(status.connected);
    const anyRunning = Boolean(status.main || status.bad || status.pusher);
    const lineLabel = estop ? "E-STOP" : !connected ? "Disconnected" : anyRunning ? "Running" : "Stopped";
    const lineTone = estop ? "bad" : !connected ? "warning" : anyRunning ? "good" : "neutral";
    const mode = String(status.mode || "unknown").toUpperCase();
    const serialPort = status.serial?.port || state.hardware?.settings?.serial?.port || "";
    const queue = status.reject_coordinator || {};
    const queueSize = Number(queue.queue_size || 0);
    const latchText = estop
      ? physical
        ? "Physical E-stop latched"
        : "Software latch active"
      : "Control ready";

    setText("lineStatus", lineLabel);
    setText("lineStatusValue", lineLabel);
    setTone("lineStatusDot", lineTone);
    setTone("sidebarLineDot", lineTone);
    setTone("systemStatusDot", lineTone);
    setText("systemStatusText", lineLabel);
    setTone("sidebarHardwareMode", lineTone, `${mode}${serialPort ? ` · ${serialPort}` : ""}`);

    setText("hardwareConnectionValue", connected ? "Connected" : "Disconnected");
    setText("hardwareModeValue", mode);
    setText("hardwareStatusText", `${mode} | ${connected ? "Connected" : "Disconnected"}${serialPort ? ` ${serialPort}` : ""} | Queue ${queueSize}`);

    const overall = byId("overallStatusPill");
    if (overall) {
      overall.textContent = estop ? "Emergency stop" : connected ? "Operational" : "Disconnected";
      overall.dataset.tone = lineTone;
    }

    const safetyPill = byId("conveyorSafetyPill");
    if (safetyPill) {
      safetyPill.textContent = estop ? "E-stop latched" : connected ? "Safe to run" : "Disconnected";
      safetyPill.dataset.tone = estop ? "bad" : connected ? "good" : "warning";
    }
    setSafetyState(
      estop ? "bad" : connected ? "good" : "warning",
      estop ? "Emergency stop active" : connected ? "Safety chain ready" : "Hardware disconnected",
      estop ? latchText : connected ? "Outputs may be commanded from the control panel" : "Reconnect hardware before starting the line"
    );

    const hardwareNote = byId("hardwareConnectionValue");
    if (hardwareNote) {
      hardwareNote.classList.toggle("is-good", connected);
      hardwareNote.classList.toggle("is-bad", !connected);
    }

    updateControlState(status);
    updateQueueUI(status);
  }

  async function fetchLineState() {
    try {
      const response = await fetch(`${apiUrl}/api/control/status`, { cache: "no-store" });
      if (!response.ok) throw new Error("Line status request failed");
      updateLineUI(await response.json());
    } catch (error) {
      console.error("Line status fetch failed:", error);
      setText("systemStatusText", "API offline");
      setTone("systemStatusDot", "bad");
      setText("lineStatus", "Offline");
      setTone("lineStatusDot", "bad");
      setTone("sidebarLineDot", "bad");
    }
  }

  async function toggleMotor(action, button) {
    if (button) button.disabled = true;
    try {
      const response = await fetch(`${apiUrl}/api/control/toggle-${action}`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || data.error || "Motor command failed");
      await fetchLineState();
    } catch (error) {
      console.error("Motor toggle failed:", error);
      showToast(error.message || "Unable to change conveyor state.");
      await fetchLineState();
    }
  }

  async function togglePusher(button) {
    if (button) button.disabled = true;
    try {
      const statusResponse = await fetch(`${apiUrl}/api/control/status`, { cache: "no-store" });
      const status = await statusResponse.json();
      const endpoint = status.pusher ? "stop-pusher" : "run-pusher";
      const response = await fetch(`${apiUrl}/api/control/${endpoint}`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || data.error || "Pusher command rejected");
      await fetchLineState();
    } catch (error) {
      console.error("Pusher command failed:", error);
      showToast(error.message || "Unable to actuate the pusher.");
      await fetchLineState();
    }
  }

  async function emergencyStop() {
    try {
      const response = await fetch(`${apiUrl}/api/control/emergency`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || "Emergency stop failed");
      showToast("Emergency stop activated. All outputs are off.", false);
      await fetchLineState();
    } catch (error) {
      console.error("Emergency stop failed:", error);
      showToast(error.message || "Emergency stop failed.");
    }
  }

  async function resumeSystem() {
    try {
      const response = await fetch(`${apiUrl}/api/control/resume`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || "Resume blocked");
      showToast("System resumed. Start the conveyor when ready.", false);
      await fetchLineState();
    } catch (error) {
      console.error("Resume failed:", error);
      showToast(error.message || "Resume failed.");
    }
  }

  function updateHardwareUI(payload) {
    const settings = payload?.settings || {};
    const connected = Boolean(payload?.connected);
    const serial = settings.serial || {};
    const safety = settings.safety || {};
    const mode = String(settings.mode || "unknown");
    state.hardware = payload;
    state.simulationMode = mode === "simulation";

    setText("hardwareModeDetail", mode.toUpperCase());
    setText("hardwareConnectionDetail", connected ? "Connected" : "Disconnected");
    setText("hardwarePortDetail", serial.port || "Not assigned");
    setText("hardwareBaudDetail", serial.baud_rate || "—");
    setText("hardwareInvalidPolicy", String(safety.invalid_policy || "—").replaceAll("_", " "));
    setText("hardwareSerialPolicy", String(safety.serial_loss_policy || "—").replaceAll("_", " "));

    const posture = byId("hardwarePosturePill");
    if (posture) {
      posture.textContent = connected ? "Connected" : "Disconnected";
      posture.dataset.tone = connected ? "good" : "warning";
    }

    const connectionDetail = byId("hardwareConnectionDetail");
    if (connectionDetail) {
      connectionDetail.classList.toggle("is-good", connected);
      connectionDetail.classList.toggle("is-bad", !connected);
    }

    const modeInput = byId("hardwareModeInput");
    if (modeInput) modeInput.value = mode;
    const portInput = byId("hardwarePortInput");
    if (portInput) portInput.value = serial.port || "";
    const baudInput = byId("hardwareBaudInput");
    if (baudInput) baudInput.value = serial.baud_rate || 115200;
    const invalidInput = byId("hardwareInvalidPolicyInput");
    if (invalidInput) invalidInput.value = safety.invalid_policy || "reject";
    const serialInput = byId("hardwareSerialLossInput");
    if (serialInput) serialInput.value = safety.serial_loss_policy || "stop_conveyor";

    const simulationPill = byId("simulationModePill");
    if (simulationPill) {
      simulationPill.textContent = state.simulationMode ? "Simulation active" : "Arduino mode";
      simulationPill.dataset.tone = state.simulationMode ? "good" : "warning";
    }
    ["simEntryBtn", "simRejectBtn", "simEstopBtn", "simClearEstopBtn"].forEach((id) => {
      const button = byId(id);
      if (button) button.disabled = !state.simulationMode;
    });
    const simulationNote = byId("simulationNote");
    if (simulationNote) {
      simulationNote.classList.toggle("callout-warning", !state.simulationMode);
      const text = simulationNote.querySelector("p");
      if (text) {
        text.textContent = state.simulationMode
          ? "Sensor and E-stop injection is available in simulation mode. Pulses are released automatically."
          : "Simulation inputs are disabled because the controller is in Arduino mode.";
      }
    }

    if (state.line) updateLineUI(state.line);
  }

  async function fetchHardwareConfig() {
    try {
      const response = await fetch(`${apiUrl}/api/hardware/config`, { cache: "no-store" });
      if (!response.ok) throw new Error("Hardware config request failed");
      updateHardwareUI(await response.json());
    } catch (error) {
      console.error("Hardware config fetch failed:", error);
    }
  }

  async function saveHardwareConfig() {
    const port = byId("hardwarePortInput")?.value.trim() || "";
    const baud = Number(byId("hardwareBaudInput")?.value || 115200);
    if (!Number.isFinite(baud) || baud < 1) {
      showToast("Enter a valid serial baud rate.");
      return;
    }
    const payload = {
      settings: {
        serial: { port, baud_rate: baud },
        safety: {
          invalid_policy: byId("hardwareInvalidPolicyInput")?.value || "reject",
          serial_loss_policy: byId("hardwareSerialLossInput")?.value || "stop_conveyor",
        },
      },
    };
    try {
      const response = await fetch(`${apiUrl}/api/hardware/config`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Failed to save hardware settings");
      updateHardwareUI(data);
      showToast("Hardware settings saved.", false);
      await fetchLineState();
    } catch (error) {
      console.error("Hardware config save failed:", error);
      showToast(error.message || "Failed to save hardware settings.");
    }
  }

  async function connectHardware() {
    try {
      const response = await fetch(`${apiUrl}/api/hardware/connect`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Connection request failed");
      showToast("Hardware connection requested.", false);
      await Promise.all([fetchLineState(), fetchHardwareConfig()]);
    } catch (error) {
      console.error("Hardware connect failed:", error);
      showToast(error.message || "Hardware connection failed.");
    }
  }

  async function disconnectHardware() {
    try {
      const response = await fetch(`${apiUrl}/api/hardware/disconnect`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Disconnect request failed");
      showToast("Hardware disconnected.", false);
      await Promise.all([fetchLineState(), fetchHardwareConfig()]);
    } catch (error) {
      console.error("Hardware disconnect failed:", error);
      showToast(error.message || "Hardware disconnect failed.");
    }
  }

  async function resetRejectQueue() {
    try {
      const response = await fetch(`${apiUrl}/api/hardware/queue/reset`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Queue reset failed");
      showToast("Reject queue reset.", false);
      await fetchLineState();
    } catch (error) {
      console.error("Queue reset failed:", error);
      showToast(error.message || "Unable to reset reject queue.");
    }
  }

  async function injectSimulationSensor(name, active) {
    if (!state.simulationMode) {
      showToast("Sensor injection is only available in simulation mode.");
      return;
    }
    try {
      const response = await fetch(`${apiUrl}/api/hardware/simulate/sensor`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, active }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Sensor injection failed");
      await fetchLineState();
      if (active) {
        window.setTimeout(async () => {
          try {
            await fetch(`${apiUrl}/api/hardware/simulate/sensor`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ name, active: false }),
            });
            await fetchLineState();
          } catch (error) {
            console.error("Sensor release failed:", error);
          }
        }, 350);
      }
    } catch (error) {
      console.error("Sensor injection failed:", error);
      showToast(error.message || "Sensor injection failed.");
    }
  }

  async function injectSimulationEstop(active) {
    if (!state.simulationMode) {
      showToast("E-stop injection is only available in simulation mode.");
      return;
    }
    try {
      const response = await fetch(`${apiUrl}/api/hardware/simulate/estop`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ active }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "E-stop injection failed");
      showToast(active ? "Simulated E-stop activated." : "Simulated E-stop cleared.", false);
      await fetchLineState();
    } catch (error) {
      console.error("E-stop injection failed:", error);
      showToast(error.message || "E-stop injection failed.");
    }
  }

  function generateReport() {
    const date = byId("reportDate")?.value;
    if (!date) {
      showToast("Select a report date first.");
      return;
    }
    window.open(`${apiUrl}/api/report?date=${encodeURIComponent(date)}`, "_blank");
  }

  function initManualValueCheck() {
    const yesBtn = byId("manualDecisionYes");
    const noBtn = byId("manualDecisionNo");
    const feedStatus = byId("cameraFeedStatus");
    const result = byId("manualValueResult");
    if (!yesBtn || !noBtn || !feedStatus || !result) return;

    const applyState = (accepted) => {
      const label = accepted ? "ACCEPTED" : "REJECTED";
      const tone = accepted ? "good" : "bad";
      feedStatus.textContent = label;
      feedStatus.dataset.tone = tone;
      result.textContent = accepted ? "Non-Defective" : "Defective";
      result.dataset.tone = tone;
    };

    yesBtn.addEventListener("click", () => applyState(true));
    noBtn.addEventListener("click", () => applyState(false));
  }
  function initForms() {
    const dateInput = byId("reportDate");
    if (dateInput) {
      const today = new Date();
      const offset = today.getTimezoneOffset();
      dateInput.value = new Date(today.getTime() - offset * 60000).toISOString().slice(0, 10);
    }
    const search = byId("historySearch");
    search?.addEventListener("input", () => {
      state.historyFilter = search.value || "";
      renderHistoryTable();
    });
  }

  function init() {
    initNavigation();
    initSidebar();
    initTheme();
    initClock();
    initVideoFrames();
    initCharts();
    initForms();
    initManualValueCheck();
    byId("cameraDeviceApply")?.addEventListener("click", applyCameraSelection);

    fetchLineState();
    fetchSummary();
    fetchMonthly();
    fetchWeekly();
    fetchCalibration();
    fetchHardwareConfig();

    setInterval(fetchLineState, 2000);
    setInterval(fetchSummary, 5000);
    setInterval(fetchMonthly, 60000);
    setInterval(fetchWeekly, 300000);
    setInterval(fetchCalibration, 15000);
  }

  window.toggleMotor = toggleMotor;
  window.togglePusher = togglePusher;
  window.emergencyStop = emergencyStop;
  window.resumeSystem = resumeSystem;
  window.saveCalibrationSettings = saveCalibrationSettings;
  window.saveHardwareConfig = saveHardwareConfig;
  window.connectHardware = connectHardware;
  window.disconnectHardware = disconnectHardware;
  window.resetRejectQueue = resetRejectQueue;
  window.fetchHardwareConfig = fetchHardwareConfig;
  window.injectSimulationSensor = injectSimulationSensor;
  window.injectSimulationEstop = injectSimulationEstop;
  window.generateReport = generateReport;

  init();
}
