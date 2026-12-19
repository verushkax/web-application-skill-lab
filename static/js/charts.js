/**
 * Chart.js visualization helper module for route comparison, peak-hour analytics,
 * historical patterns, carbon savings, and ML model benchmarks.
 */

window.CommuteCharts = (function () {
  const instances = {};

  function getThemeColors() {
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    return {
      text: dark ? "#cbd5e1" : "#334155",
      grid: dark ? "rgba(148, 163, 184, 0.14)" : "rgba(15, 23, 42, 0.08)",
    };
  }

  function renderChart(id, config) {
    const el = document.getElementById(id);
    if (!el) return;
    if (instances[id]) {
      instances[id].destroy();
    }
    instances[id] = new Chart(el.getContext("2d"), config);
  }

  function renderRouteModelChart(route) {
    const colors = getThemeColors();
    const ml = route.ml_prediction;
    if (!ml) return;
    const labels = ["Scheduled", "Linear Reg", "Random Forest", "XGBoost"];
    const values = [
      route.time_breakdown.scheduled_total_min,
      ml.all_models_min.linear_regression,
      ml.all_models_min.random_forest,
      ml.all_models_min.xgboost,
    ];
    renderChart("routeModelChart", {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Minutes",
            data: values,
            backgroundColor: ["#94a3b8", "#38bdf8", "#a855f7", "#2563eb"],
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: colors.text, font: { size: 11 } }, grid: { display: false } },
          y: {
            beginAtZero: true,
            ticks: { color: colors.text, font: { size: 11 } },
            grid: { color: colors.grid },
          },
        },
      },
    });
  }

  function renderRouteCompareChart(routes) {
    const colors = getThemeColors();
    const labels = routes.map((r, i) => `R${i + 1}: ${r.mode_label}`);
    renderChart("routeCompareChart", {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Predicted Time (min)",
            data: routes.map((r) => r.time_breakdown.predicted_total_min),
            backgroundColor: "#2563eb",
            borderRadius: 5,
          },
          {
            label: "Fare (₹)",
            data: routes.map((r) => r.fare.total_fare),
            backgroundColor: "#16a34a",
            borderRadius: 5,
          },
          {
            label: "Wait + Walk (min)",
            data: routes.map((r) => +(r.time_breakdown.wait_min + r.time_breakdown.walk_min).toFixed(1)),
            backgroundColor: "#f59e0b",
            borderRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: {
          legend: { labels: { color: colors.text, font: { size: 11 } } },
        },
        scales: {
          x: { ticks: { color: colors.text, font: { size: 11 } }, grid: { display: false } },
          y: {
            beginAtZero: true,
            ticks: { color: colors.text, font: { size: 11 } },
            grid: { color: colors.grid },
          },
        },
      },
    });
  }

  function renderAnalyticsCharts(peak, hist) {
    const colors = getThemeColors();

    // 1. Peak-hour duration
    renderChart("peakDurationChart", {
      type: "line",
      data: {
        labels: peak.labels,
        datasets: [
          {
            label: "Bus Only",
            data: peak.duration_min.bus_only,
            borderColor: "#ea580c",
            backgroundColor: "rgba(234, 88, 12, 0.12)",
            tension: 0.35,
            fill: true,
          },
          {
            label: "Bus + Metro",
            data: peak.duration_min.combined,
            borderColor: "#0284c7",
            backgroundColor: "rgba(2, 132, 199, 0.08)",
            tension: 0.35,
          },
          {
            label: "Metro Only",
            data: peak.duration_min.metro_only,
            borderColor: "#7c3aed",
            backgroundColor: "rgba(124, 58, 237, 0.08)",
            tension: 0.35,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: colors.text } } },
        scales: {
          x: { ticks: { color: colors.text }, grid: { display: false } },
          y: { ticks: { color: colors.text }, grid: { color: colors.grid } },
        },
      },
    });

    // 2. Traffic profile weekday vs weekend
    renderChart("peakTrafficChart", {
      type: "line",
      data: {
        labels: peak.labels,
        datasets: [
          {
            label: "Weekday Traffic %",
            data: peak.weekday_traffic_pct,
            borderColor: "#dc2626",
            backgroundColor: "rgba(220, 38, 38, 0.15)",
            tension: 0.35,
            fill: true,
          },
          {
            label: "Weekend Traffic %",
            data: peak.weekend_traffic_pct,
            borderColor: "#16a34a",
            backgroundColor: "rgba(22, 163, 74, 0.10)",
            tension: 0.35,
            fill: true,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: colors.text } } },
        scales: {
          x: { ticks: { color: colors.text }, grid: { display: false } },
          y: { min: 0, max: 100, ticks: { color: colors.text }, grid: { color: colors.grid } },
        },
      },
    });

    // 3. By day of week
    renderChart("byDayChart", {
      type: "bar",
      data: {
        labels: hist.by_day.map((d) => d.day),
        datasets: [
          {
            label: "Avg Duration (min)",
            data: hist.by_day.map((d) => d.avg_duration),
            backgroundColor: "#2563eb",
            borderRadius: 6,
          },
          {
            label: "Avg Delay (min)",
            data: hist.by_day.map((d) => d.avg_delay),
            backgroundColor: "#f59e0b",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: colors.text } } },
        scales: {
          x: { ticks: { color: colors.text }, grid: { display: false } },
          y: { beginAtZero: true, ticks: { color: colors.text }, grid: { color: colors.grid } },
        },
      },
    });

    // 4. CO2 emissions comparison
    renderChart("emissionsChart", {
      type: "bar",
      data: {
        labels: hist.emissions_15km.map((e) => e.mode),
        datasets: [
          {
            label: "g CO₂ / 15 km",
            data: hist.emissions_15km.map((e) => e.co2_g),
            backgroundColor: ["#dc2626", "#f97316", "#eab308", "#0284c7", "#0d9488", "#16a34a"],
            borderRadius: 6,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        plugins: { legend: { display: false } },
        scales: {
          x: { beginAtZero: true, ticks: { color: colors.text }, grid: { color: colors.grid } },
          y: { ticks: { color: colors.text }, grid: { display: false } },
        },
      },
    });

    // 5. Weather delay
    renderChart("weatherDelayChart", {
      type: "bar",
      data: {
        labels: hist.by_weather.map((w) => w.weather.replace("_", " ").toUpperCase()),
        datasets: [
          {
            label: "Avg Delay (min)",
            data: hist.by_weather.map((w) => w.avg_delay),
            backgroundColor: "#0891b2",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: colors.text }, grid: { display: false } },
          y: { beginAtZero: true, ticks: { color: colors.text }, grid: { color: colors.grid } },
        },
      },
    });

    // 6. Monthly trend
    renderChart("monthlyTrendChart", {
      type: "line",
      data: {
        labels: hist.monthly_trend.map((m) => m.month),
        datasets: [
          {
            label: "Avg Duration (min)",
            data: hist.monthly_trend.map((m) => m.avg_duration),
            borderColor: "#7c3aed",
            tension: 0.3,
          },
          {
            label: "Avg Delay (min)",
            data: hist.monthly_trend.map((m) => m.avg_delay),
            borderColor: "#ea580c",
            tension: 0.3,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: colors.text } } },
        scales: {
          x: { ticks: { color: colors.text }, grid: { display: false } },
          y: { beginAtZero: true, ticks: { color: colors.text }, grid: { color: colors.grid } },
        },
      },
    });
  }

  function renderMlCharts(metrics) {
    const colors = getThemeColors();
    const list = Object.values(metrics.models);

    // Benchmark MAE & RMSE
    renderChart("mlBenchmarkChart", {
      type: "bar",
      data: {
        labels: list.map((m) => m.label.replace(" Regressor", "").replace(" (Baseline)", "")),
        datasets: [
          {
            label: "MAE (min)",
            data: list.map((m) => m.mae),
            backgroundColor: "#2563eb",
            borderRadius: 6,
          },
          {
            label: "RMSE (min)",
            data: list.map((m) => m.rmse),
            backgroundColor: "#7c3aed",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: colors.text } } },
        scales: {
          x: { ticks: { color: colors.text }, grid: { display: false } },
          y: { beginAtZero: true, ticks: { color: colors.text }, grid: { color: colors.grid } },
        },
      },
    });

    // Actual vs predicted scatter
    const pts = (metrics.actual_vs_predicted || []).map((p) => ({ x: p.actual, y: p.predicted }));
    const maxVal = Math.max(60, ...pts.map((p) => Math.max(p.x, p.y)));
    renderChart("mlScatterChart", {
      type: "scatter",
      data: {
        datasets: [
          {
            label: `${metrics.best_model_label} Predictions`,
            data: pts,
            backgroundColor: "rgba(37, 99, 235, 0.65)",
            pointRadius: 4,
          },
          {
            label: "Ideal Fit (y = x)",
            type: "line",
            data: [
              { x: 0, y: 0 },
              { x: Math.ceil(maxVal), y: Math.ceil(maxVal) },
            ],
            borderColor: "#dc2626",
            borderDash: [6, 5],
            borderWidth: 2,
            pointRadius: 0,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: colors.text } } },
        scales: {
          x: { title: { display: true, text: "Actual (min)", color: colors.text }, ticks: { color: colors.text }, grid: { color: colors.grid } },
          y: { title: { display: true, text: "Predicted (min)", color: colors.text }, ticks: { color: colors.text }, grid: { color: colors.grid } },
        },
      },
    });

    // Feature importances
    const feats = metrics.feature_importances || [];
    renderChart("mlImportanceChart", {
      type: "bar",
      data: {
        labels: feats.map((f) => f.feature),
        datasets: [
          {
            label: "Importance (%)",
            data: feats.map((f) => f.importance),
            backgroundColor: "#0d9488",
            borderRadius: 6,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        plugins: { legend: { display: false } },
        scales: {
          x: { beginAtZero: true, ticks: { color: colors.text }, grid: { color: colors.grid } },
          y: { ticks: { color: colors.text, font: { size: 11 } }, grid: { display: false } },
        },
      },
    });
  }

  return {
    renderRouteModelChart,
    renderRouteCompareChart,
    renderAnalyticsCharts,
    renderMlCharts,
  };
})();
