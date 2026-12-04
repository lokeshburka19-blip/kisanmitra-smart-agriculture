// Lightweight offline SVG chart helpers for farmer-friendly visualizations

window.KisanCharts = {
  renderBarChart(containerEl, items, options = {}) {
    if (!containerEl) return;
    if (!items || items.length === 0) {
      containerEl.innerHTML = `<p class="kpi-sub">No chart data available.</p>`;
      return;
    }
    const maxVal = Math.max(...items.map(i => Math.abs(i.value)), 1);
    const unit = options.unit || "";
    const colorFn = options.colorFn || ((v) => v >= 0 ? "#2e7d32" : "#b91c1c");

    const rows = items.map(item => {
      const pct = Math.min(100, Math.round((Math.abs(item.value) / maxVal) * 100));
      const color = item.color || colorFn(item.value);
      const valText = options.format ? options.format(item.value) : `${item.value}${unit}`;
      return `
        <div style="margin-bottom:10px;">
          <div style="display:flex;justify-content:space-between;font-size:0.9rem;font-weight:600;margin-bottom:4px;">
            <span>${item.label}</span>
            <span>${valText}</span>
          </div>
          <div style="background:#e8efe6;border-radius:8px;height:16px;overflow:hidden;">
            <div style="width:${pct}%;background:${color};height:100%;border-radius:8px;transition:width 0.3s ease;"></div>
          </div>
        </div>
      `;
    }).join("");

    containerEl.innerHTML = rows;
  },

  renderLineChart(containerEl, points, options = {}) {
    if (!containerEl) return;
    if (!points || points.length < 2) {
      containerEl.innerHTML = `<p class="kpi-sub">Not enough points to draw trend line.</p>`;
      return;
    }
    const width = 680;
    const height = 220;
    const padL = 56, padR = 20, padT = 18, padB = 34;
    const vals = points.map(p => Number(p.value));
    const minV = Math.min(...vals) * 0.95;
    const maxV = Math.max(...vals) * 1.05 || 1;
    const spanV = maxV - minV || 1;

    const xFor = (i) => padL + (i / (points.length - 1)) * (width - padL - padR);
    const yFor = (v) => padT + (1 - (v - minV) / spanV) * (height - padT - padB);

    const polyPoints = points.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.value).toFixed(1)}`).join(" ");
    const areaPoints = `${padL},${height - padB} ${polyPoints} ${xFor(points.length - 1).toFixed(1)},${height - padB}`;

    const yTicks = [0, 0.5, 1].map(t => {
      const v = minV + t * spanV;
      const y = yFor(v);
      return `
        <line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" stroke="#e2eadf" stroke-dasharray="3 3"/>
        <text x="${padL - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#556657">₹${Math.round(v)}</text>
      `;
    }).join("");

    const step = Math.max(1, Math.floor(points.length / 6));
    const xLabels = points.map((p, i) => {
      if (i % step !== 0 && i !== points.length - 1) return "";
      return `<text x="${xFor(i)}" y="${height - 10}" text-anchor="middle" font-size="11" fill="#556657">${p.label}</text>`;
    }).join("");

    const dots = points.map((p, i) =>
      `<circle cx="${xFor(i).toFixed(1)}" cy="${yFor(p.value).toFixed(1)}" r="3.2" fill="#1b5e20"><title>${p.label}: ₹${p.value}</title></circle>`
    ).join("");

    containerEl.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" style="width:100%;max-width:${width}px;height:auto;display:block;">
        ${yTicks}
        <polygon points="${areaPoints}" fill="rgba(46,125,50,0.12)" />
        <polyline fill="none" stroke="#1b5e20" stroke-width="2.6" points="${polyPoints}" />
        ${dots}
        ${xLabels}
      </svg>
    `;
  }
};
