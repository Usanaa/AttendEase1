/**
 * Custom responsive SVG chart renderers for AttendEase Dashboard.
 */
window.AttendEaseCharts = {
  escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  },

  renderEmpty(container, message) {
    container.innerHTML = `
      <div class="empty-state">
        <div class="empty-state-badge">${window.AttendEaseIcons?.reports || ""}</div>
        <p>${this.escapeHtml(message)}</p>
      </div>
    `;
  },

  renderSubjectBarChart(container, subjectSummaries, threshold = 75) {
    if (!container) return;
    const activeSubjects = (subjectSummaries || []).slice(0, 8);
    if (activeSubjects.length === 0) {
      this.renderEmpty(container, "Add subjects and record attendance to view the chart.");
      return;
    }

    const width = 560;
    const height = 228;
    const padLeft = 40;
    const padRight = 18;
    const padTop = 22;
    const padBottom = 46;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;
    const step = plotW / activeSubjects.length;
    const barW = Math.min(44, step * 0.56);

    const safeThreshold = Math.max(1, Math.min(100, Number(threshold) || 75));
    const thresholdY = padTop + plotH * (1 - safeThreshold / 100);

    const gridLines = [0, 25, 50, 75, 100]
      .map((tick) => {
        const y = padTop + plotH * (1 - tick / 100);
        return `
          <line x1="${padLeft}" y1="${y}" x2="${width - padRight}" y2="${y}"
                stroke="currentColor" stroke-opacity="0.1" stroke-width="1" />
          <text x="${padLeft - 8}" y="${y + 4}" text-anchor="end"
                font-size="10" fill="currentColor" opacity="0.65">${tick}%</text>
        `;
      })
      .join("");

    const bars = activeSubjects
      .map((sub, idx) => {
        const pct = Math.max(0, Math.min(100, Number(sub.attendance_percentage) || 0));
        const barH = (pct / 100) * plotH;
        const x = padLeft + idx * step + (step - barW) / 2;
        const y = padTop + plotH - barH;
        const fill = pct < safeThreshold && sub.total_records > 0 ? "url(#barGradAlert)" : "url(#barGradOk)";
        const label = sub.subject_code || sub.subject_name.slice(0, 8);
        return `
          <g>
            <rect x="${x}" y="${padTop}" width="${barW}" height="${plotH}" rx="8"
                  fill="currentColor" fill-opacity="0.04" />
            <rect x="${x}" y="${y}" width="${barW}" height="${Math.max(barH, 2)}" rx="8"
                  fill="${fill}">
              <title>${this.escapeHtml(sub.subject_name)} (${this.escapeHtml(sub.subject_code)}): ${pct}%</title>
            </rect>
            <text x="${x + barW / 2}" y="${Math.max(y - 6, 12)}" text-anchor="middle"
                  font-size="10.5" font-weight="700" fill="currentColor">${pct}%</text>
            <text x="${x + barW / 2}" y="${height - 16}" text-anchor="middle"
                  font-size="10.5" font-weight="600" fill="currentColor" opacity="0.78">${this.escapeHtml(label)}</text>
          </g>
        `;
      })
      .join("");

    container.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" width="100%" height="228" role="img" aria-label="Subject-wise attendance chart">
        <defs>
          <linearGradient id="barGradOk" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#ec4899" />
            <stop offset="100%" stop-color="#8b5cf6" />
          </linearGradient>
          <linearGradient id="barGradAlert" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#fb7185" />
            <stop offset="100%" stop-color="#db2777" />
          </linearGradient>
        </defs>
        ${gridLines}
        <line x1="${padLeft}" y1="${thresholdY}" x2="${width - padRight}" y2="${thresholdY}"
              stroke="#ec4899" stroke-width="1.5" stroke-dasharray="5 5" />
        ${bars}
      </svg>
    `;
  },

  renderHealthDonutChart(container, dist) {
    if (!container) return;
    const healthy = dist?.healthy || 0;
    const warning = dist?.warning || 0;
    const critical = dist?.critical || 0;
    const noRecords = dist?.no_records || 0;
    const total = healthy + warning + critical + noRecords;

    if (total === 0) {
      this.renderEmpty(container, "Add students to visualize attendance standing distribution.");
      return;
    }

    const segments = [
      { label: "Healthy (>= 75%)", value: healthy, color: "#8b5cf6" },
      { label: "Warning (60–74%)", value: warning, color: "#f472b6" },
      { label: "Critical (< 60%)", value: critical, color: "#db2777" },
      { label: "No Records Yet", value: noRecords, color: "#ddd6fe" },
    ];

    const r = 64;
    const c = 2 * Math.PI * r;
    let offset = 0;

    const arcs = segments
      .filter((s) => s.value > 0)
      .map((seg) => {
        const frac = seg.value / total;
        const dash = frac * c;
        const svgArc = `
          <circle cx="90" cy="90" r="${r}" fill="none" stroke="${seg.color}"
                  stroke-width="22" stroke-dasharray="${dash} ${c - dash}"
                  stroke-dashoffset="${-offset}" transform="rotate(-90 90 90)">
            <title>${seg.label}: ${seg.value}</title>
          </circle>
        `;
        offset += dash;
        return svgArc;
      })
      .join("");

    const legend = segments
      .map(
        (seg) => `
          <div class="legend-row">
            <span class="legend-swatch" style="background:${seg.color};"></span>
            <span>${seg.label}: <strong>${seg.value}</strong></span>
          </div>
        `
      )
      .join("");

    container.innerHTML = `
      <svg width="180" height="180" viewBox="0 0 180 180" role="img" aria-label="Attendance health distribution">
        <circle cx="90" cy="90" r="${r}" fill="none" stroke="currentColor" stroke-opacity="0.08" stroke-width="22" />
        ${arcs}
        <text x="90" y="86" text-anchor="middle" font-size="22" font-weight="800" fill="currentColor">${total}</text>
        <text x="90" y="106" text-anchor="middle" font-size="11" fill="currentColor" opacity="0.68">Students</text>
      </svg>
      <div class="donut-legend">${legend}</div>
    `;
  },

  renderDailyTrendChart(container, trend) {
    if (!container) return;
    if (!trend || trend.length === 0) {
      this.renderEmpty(container, "Record daily attendance to see the recent trend.");
      return;
    }

    const width = 520;
    const height = 220;
    const padL = 40;
    const padR = 22;
    const padT = 20;
    const padB = 38;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;

    const points = trend.map((item, idx) => {
      const x =
        trend.length === 1
          ? padL + plotW / 2
          : padL + (idx / (trend.length - 1)) * plotW;
      const pct = Math.max(0, Math.min(100, Number(item.percentage) || 0));
      const y = padT + plotH * (1 - pct / 100);
      return { x, y, pct, date: item.date };
    });

    const polyline = points.map((p) => `${p.x},${p.y}`).join(" ");
    const areaPath =
      points.length > 1
        ? `M ${points[0].x},${padT + plotH} L ${points
            .map((p) => `${p.x},${p.y}`)
            .join(" L ")} L ${points[points.length - 1].x},${padT + plotH} Z`
        : "";

    const dots = points
      .map(
        (p) => `
        <circle cx="${p.x}" cy="${p.y}" r="5" fill="#ec4899" stroke="#ffffff" stroke-width="2">
          <title>${p.date}: ${p.pct}%</title>
        </circle>
        <text x="${p.x}" y="${Math.max(p.y - 10, 12)}" text-anchor="middle"
              font-size="10.5" font-weight="700" fill="currentColor">${p.pct}%</text>
        <text x="${p.x}" y="${height - 12}" text-anchor="middle"
              font-size="10" fill="currentColor" opacity="0.72">${p.date.slice(5)}</text>
      `
      )
      .join("");

    container.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" width="100%" height="220" role="img" aria-label="Daily attendance trend">
        <defs>
          <linearGradient id="trendAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#ec4899" stop-opacity="0.32" />
            <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0.02" />
          </linearGradient>
        </defs>
        <line x1="${padL}" y1="${padT + plotH * 0.25}" x2="${width - padR}" y2="${padT + plotH * 0.25}"
              stroke="#ec4899" stroke-opacity="0.45" stroke-dasharray="4 4" />
        <line x1="${padL}" y1="${padT + plotH}" x2="${width - padR}" y2="${padT + plotH}"
              stroke="currentColor" stroke-opacity="0.14" />
        ${areaPath ? `<path d="${areaPath}" fill="url(#trendAreaGrad)" />` : ""}
        ${points.length > 1 ? `<polyline fill="none" stroke="#8b5cf6" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" points="${polyline}" />` : ""}
        ${dots}
      </svg>
    `;
  },
};
