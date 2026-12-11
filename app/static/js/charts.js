/* Lightweight responsive SVG charting library for EduMate (zero external CDN dependency) */
window.EduCharts = (function () {
  const PALETTE = ["#2563eb", "#0b1736", "#3b82f6", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#6366f1"];

  function escapeXml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderBarChart(container, dataObj, options = {}) {
    if (!container) return;
    const entries = Object.entries(dataObj || {});
    if (!entries.length) {
      container.innerHTML = `<div style="padding:32px;text-align:center;color:#64748b;">No records yet</div>`;
      return;
    }
    const maxVal = Math.max(1, ...entries.map(([, v]) => Number(v) || 0));
    const horizontal = Boolean(options.horizontal);

    if (horizontal) {
      let html = `<div style="display:flex;flex-direction:column;gap:10px;">`;
      entries.forEach(([label, val], idx) => {
        const pct = Math.round(((Number(val) || 0) / maxVal) * 100);
        const color = options.colors?.[label] || PALETTE[idx % PALETTE.length];
        html += `
          <div>
            <div style="display:flex;justify-content:space-between;font-size:0.83rem;font-weight:600;margin-bottom:4px;">
              <span>${escapeXml(label)}</span>
              <span style="color:#0b1736;">${val}</span>
            </div>
            <div style="height:10px;background:#eff6ff;border-radius:999px;overflow:hidden;">
              <div style="width:${pct}%;height:100%;background:${color};border-radius:999px;transition:width .35s ease;"></div>
            </div>
          </div>`;
      });
      html += `</div>`;
      container.innerHTML = html;
      return;
    }

    const w = 520;
    const h = 220;
    const padL = 36;
    const padB = 46;
    const padT = 18;
    const plotW = w - padL - 16;
    const plotH = h - padT - padB;
    const barW = Math.min(44, Math.max(18, (plotW / entries.length) * 0.56));
    const step = plotW / entries.length;

    let svg = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block;">`;
    for (let g = 0; g <= 4; g++) {
      const y = padT + (plotH * g) / 4;
      const tick = Math.round(maxVal * (1 - g / 4));
      svg += `<line x1="${padL}" y1="${y}" x2="${w - 10}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3 3"/>`;
      svg += `<text x="${padL - 6}" y="${y + 4}" text-anchor="end" font-size="10" fill="#64748b">${tick}</text>`;
    }

    entries.forEach(([label, val], idx) => {
      const v = Number(val) || 0;
      const bh = (v / maxVal) * plotH;
      const x = padL + idx * step + (step - barW) / 2;
      const y = padT + plotH - bh;
      const color = options.colors?.[label] || PALETTE[idx % PALETTE.length];
      const shortLabel = label.length > 11 ? label.slice(0, 10) + "…" : label;
      svg += `<rect x="${x}" y="${y}" width="${barW}" height="${Math.max(2, bh)}" rx="6" fill="${color}"><title>${escapeXml(label)}: ${v}</title></rect>`;
      svg += `<text x="${x + barW / 2}" y="${y - 5}" text-anchor="middle" font-size="10" font-weight="700" fill="#0f172a">${v}</text>`;
      svg += `<text x="${x + barW / 2}" y="${h - 16}" text-anchor="middle" font-size="9.5" fill="#475569">${escapeXml(shortLabel)}</text>`;
    });
    svg += `</svg>`;
    container.innerHTML = svg;
  }

  function renderDonutChart(container, dataObj, options = {}) {
    if (!container) return;
    const entries = Object.entries(dataObj || {}).filter(([, v]) => Number(v) > 0);
    const total = entries.reduce((acc, [, v]) => acc + Number(v), 0);
    if (!total) {
      container.innerHTML = `<div style="padding:32px;text-align:center;color:#64748b;">No distribution data yet</div>`;
      return;
    }

    const r = 56;
    const c = 2 * Math.PI * r;
    let offset = 0;
    let circles = "";
    let legend = "";

    entries.forEach(([label, val], idx) => {
      const pct = Number(val) / total;
      const dash = pct * c;
      const color = options.colors?.[label] || PALETTE[idx % PALETTE.length];
      circles += `<circle cx="80" cy="80" r="${r}" fill="transparent" stroke="${color}" stroke-width="22" stroke-dasharray="${dash} ${c - dash}" stroke-dashoffset="${-offset}"><title>${escapeXml(label)}: ${val}</title></circle>`;
      offset += dash;
      legend += `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:0.84rem;">
          <span style="display:flex;align-items:center;gap:7px;"><span style="width:10px;height:10px;border-radius:3px;background:${color};display:inline-block;"></span>${escapeXml(label)}</span>
          <strong>${val} (${Math.round(pct * 100)}%)</strong>
        </div>`;
    });

    container.innerHTML = `
      <div style="display:flex;align-items:center;gap:22px;flex-wrap:wrap;justify-content:center;">
        <svg width="160" height="160" viewBox="0 0 160 160" style="transform:rotate(-90deg);">
          <circle cx="80" cy="80" r="${r}" fill="transparent" stroke="#eff6ff" stroke-width="22"/>
          ${circles}
        </svg>
        <div style="display:flex;flex-direction:column;gap:8px;min-width:170px;">
          ${legend}
        </div>
      </div>`;
  }

  function renderTrendChart(container, labels, seriesA, seriesB, nameA = "Submitted", nameB = "Resolved") {
    if (!container || !labels || !labels.length) return;
    const maxVal = Math.max(2, ...seriesA, ...seriesB);
    const w = 540;
    const h = 210;
    const padL = 34;
    const padR = 16;
    const padT = 18;
    const padB = 34;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const stepX = labels.length > 1 ? plotW / (labels.length - 1) : plotW;

    const pts = (arr) =>
      arr
        .map((v, i) => {
          const x = padL + i * stepX;
          const y = padT + plotH - (v / maxVal) * plotH;
          return `${x},${y}`;
        })
        .join(" ");

    let svg = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block;">`;
    for (let g = 0; g <= 4; g++) {
      const y = padT + (plotH * g) / 4;
      const tick = Math.round(maxVal * (1 - g / 4));
      svg += `<line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3 3"/>`;
      svg += `<text x="${padL - 6}" y="${y + 4}" text-anchor="end" font-size="10" fill="#64748b">${tick}</text>`;
    }

    svg += `<polyline fill="none" stroke="#2563eb" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" points="${pts(seriesA)}"/>`;
    svg += `<polyline fill="none" stroke="#10b981" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" points="${pts(seriesB)}"/>`;

    labels.forEach((lbl, i) => {
      const x = padL + i * stepX;
      const yA = padT + plotH - (seriesA[i] / maxVal) * plotH;
      const yB = padT + plotH - (seriesB[i] / maxVal) * plotH;
      svg += `<circle cx="${x}" cy="${yA}" r="4" fill="#2563eb"><title>${escapeXml(lbl)} ${nameA}: ${seriesA[i]}</title></circle>`;
      svg += `<circle cx="${x}" cy="${yB}" r="4" fill="#10b981"><title>${escapeXml(lbl)} ${nameB}: ${seriesB[i]}</title></circle>`;
      svg += `<text x="${x}" y="${h - 10}" text-anchor="middle" font-size="9.5" fill="#475569">${escapeXml(lbl)}</text>`;
    });

    svg += `</svg>`;
    svg += `<div style="display:flex;gap:18px;justify-content:center;font-size:0.82rem;margin-top:6px;">
      <span><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#2563eb;margin-right:5px;"></span>${escapeXml(nameA)}</span>
      <span><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:#10b981;margin-right:5px;"></span>${escapeXml(nameB)}</span>
    </div>`;
    container.innerHTML = svg;
  }

  return { renderBarChart, renderDonutChart, renderTrendChart };
})();
