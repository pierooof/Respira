(function () {
  const box = document.getElementById("history");
  const tabs = document.getElementById("metric");
  const note = document.getElementById("history-note");
  const css = getComputedStyle(document.documentElement);
  const ink = css.getPropertyValue("--ink").trim(), ink2 = css.getPropertyValue("--ink-2").trim(), line = css.getPropertyValue("--line").trim();
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Okabe-Ito: distinguible también con daltonismo
  const PALETTE = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9"];
  const LABELS = { eaqi: "EAQI", pm10: "PM10 (µg/m³)", pm2_5: "PM2.5 (µg/m³)", no2: "NO₂ (µg/m³)", o3: "O₃ (µg/m³)" };
  Chart.defaults.font.family = css.getPropertyValue("--font");
  Chart.defaults.color = ink2;
  Chart.defaults.animation = still ? false : { duration: 700 };
  let airChart, data;

  const fmt = (iso) => { const [, m, d] = iso.split("-"); return d + "/" + m; };
  const level = (v) => { const i = data.aqi_bounds.findIndex((b) => v <= b); return i < 0 ? 5 : i; };

  // bandas de nivel del EAQI al fondo: se ve de un vistazo en qué zona estuvo el aire
  const bands = {
    id: "bands",
    beforeDatasetsDraw(chart) {
      if (chart.options.plugins.bands === false) return;
      const { ctx, chartArea: a, scales: { y } } = chart;
      const edges = [0, ...data.aqi_bounds, Infinity];
      data.aqi_colors.forEach((c, i) => {
        const top = y.getPixelForValue(Math.min(edges[i + 1], y.max)), bottom = y.getPixelForValue(Math.max(edges[i], y.min));
        if (top >= bottom) return;
        ctx.save(); ctx.globalAlpha = 0.16; ctx.fillStyle = c; ctx.fillRect(a.left, top, a.right - a.left, bottom - top); ctx.restore();
      });
    },
  };

  function draw(key) {
    airChart && airChart.destroy();
    const isAqi = key === "eaqi";
    airChart = new Chart(document.getElementById("chart-air"), {
      type: "line", plugins: [bands],
      data: { labels: data.dates.map(fmt), datasets: [{
        label: LABELS[key], data: data[key], borderColor: ink, borderWidth: 2, tension: 0.3, fill: false,
        pointRadius: (c) => (c.dataIndex === data.dates.length - 1 ? 5 : 0), pointHoverRadius: 6,
        pointBackgroundColor: (c) => (isAqi ? data.aqi_colors[level(c.raw)] : ink), pointBorderColor: ink, pointBorderWidth: 2,
      }] },
      options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false }, bands: isAqi ? {} : false },
        scales: { y: { beginAtZero: true, grid: { color: line }, border: { display: false } }, x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } } } },
    });
  }

  fetch(box.dataset.url).then((r) => r.json()).then((d) => {
    data = d;
    if (d.dates.length < 2) note.textContent = "El histórico se va guardando cada día; vuelve en unos días para ver la evolución completa.";
    draw("eaqi");
    const kinds = Object.keys(d.pollen).filter((k) => d.pollen[k].some((v) => v != null && v > 0));
    const pollenBox = document.getElementById("chart-pollen");
    if (!kinds.length) { pollenBox.closest(".chart-box").replaceWith(Object.assign(document.createElement("p"), { className: "muted", textContent: "Sin polen registrado en este periodo." })); }
    else new Chart(pollenBox, {
      type: "line",
      data: { labels: d.dates.map(fmt), datasets: kinds.map((k, i) => ({
        label: d.pollen_names[k], data: d.pollen[k], borderColor: PALETTE[i % PALETTE.length], borderWidth: 2, tension: 0.3, pointRadius: 0, pointHoverRadius: 5,
      })) },
      options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { labels: { usePointStyle: true, boxWidth: 8 } } },
        scales: { y: { beginAtZero: true, grid: { color: line }, border: { display: false } }, x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } } } },
    });
    tabs.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-metric]"); if (!b) return;
      tabs.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
      draw(b.dataset.metric);
    });
  });
})();
