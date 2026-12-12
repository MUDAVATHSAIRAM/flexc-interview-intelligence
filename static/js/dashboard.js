/* Chart.js rendering for the analytics dashboard. Data comes from #charts-data (JSON). */
(function () {
  "use strict";
  const el = document.getElementById("charts-data");
  if (!el || !window.Chart) return;
  const data = JSON.parse(el.textContent);
  const css = getComputedStyle(document.documentElement);
  const color = name => css.getPropertyValue("--flexc-" + name).trim();
  const primary = () => color("primary");
  const accent = () => color("accent");
  const palette = ["#22a06b", "#9380e4", "#e2483d", "#2bb3c0", "#a0a8b5", "#f2c94c", "#7286a1", "#9b51e0", "#56ccf2", "#27ae60", "#eb5757", "#bb6bd9", "#f2994a", "#828282", "#219653"];
  function sliceColor({ dataIndex }) {
    if (dataIndex === 0) return primary();
    if (dataIndex === 1) return accent();
    return palette[(dataIndex - 2) % palette.length];
  }
  Chart.defaults.font.family = css.getPropertyValue("--flexc-font");
  function updateTheme() {
    Chart.defaults.color = color("muted");
    Chart.defaults.borderColor = color("chart-grid");
    Chart.defaults.elements.arc.borderColor = color("card");
    const tooltip = Chart.defaults.plugins.tooltip;
    tooltip.backgroundColor = color("text");
    tooltip.titleColor = tooltip.bodyColor = color("card");
    Object.values(Chart.instances).forEach(chart => {
      // Chart.js copies scale defaults into the chart when it is created.
      Object.values(chart.options.scales).forEach(axis => {
        axis.ticks.color = Chart.defaults.color;
        axis.grid.color = axis.border.color = Chart.defaults.borderColor;
      });
      chart.update("none");
    });
  }
  updateTheme();
  document.addEventListener("flexc:themechange", updateTheme);

  function make(id, config) {
    const canvas = document.getElementById(id);
    if (!canvas) return;
    if (!config.data.labels.length) {
      canvas.parentElement.innerHTML = '<div class="empty-state"><i class="bi bi-bar-chart"></i>No data yet</div>';
      return;
    }
    new Chart(canvas, config);
  }
  make("pipelineChart", { type: "bar", data: { labels: data.pipeline.map(d => d.label),
      datasets: [{ label: "Candidates", data: data.pipeline.map(d => d.value), backgroundColor: primary, borderRadius: 6 }] },
    options: { indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { ticks: { precision: 0 } } } } });
  make("completionChart", { type: "doughnut", data: { labels: (data.completion.submitted + data.completion.pending) ? ["Submitted", "Pending"] : [],
      datasets: [{ data: [data.completion.submitted, data.completion.pending], backgroundColor: sliceColor }] },
    options: { maintainAspectRatio: false, cutout: "65%" } });
  make("workloadChart", { type: "bar", data: { labels: data.workload.map(d => d.label),
      datasets: [{ label: "Active", data: data.workload.map(d => d.active), backgroundColor: accent, borderRadius: 6 },
                 { label: "Completed", data: data.workload.map(d => d.completed), backgroundColor: primary, borderRadius: 6 }] },
    options: { maintainAspectRatio: false, scales: { y: { ticks: { precision: 0 } } } } });
  make("coverageChart", { type: "bar", data: { labels: data.coverage.map(d => d.label),
      datasets: [{ label: "Assessed", data: data.coverage.map(d => d.assessed), backgroundColor: primary, stack: "s" },
                 { label: "N/A", data: data.coverage.map(d => d.na), backgroundColor: () => color("chart-na"), stack: "s" }] },
    options: { maintainAspectRatio: false, scales: { x: { stacked: true }, y: { stacked: true, ticks: { precision: 0 } } } } });
  make("deliveryChart", { type: "pie", data: { labels: data.delivery.map(d => d.label),
      datasets: [{ data: data.delivery.map(d => d.value), backgroundColor: sliceColor }] }, options: { maintainAspectRatio: false } });
})();
