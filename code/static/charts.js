// All of the dashboard's charts live in this file.
// stats.html loads it before its own script, so these functions can be
// called from there. formatStatValue comes from stats.html.

// Scrims to leave out of every chart.
const HIDDEN_SCRIMS = ["4864"];

// The charts on the Charts tab: which stat each one shows and where it goes.
const CHARTS = [
  { metric: "eliminations", container: "#eliminations-chart" },
  { metric: "damage_dealt", container: "#damage-chart" },
  { metric: "healing_dealt", container: "#healing-chart" },
];

// Draw every chart. Pass an empty list to show the "no file" message.
function renderCharts(maps) {
  // Keep only the maps from scrims we want to show.
  const shownMaps = [];
  for (const map of maps) {
    if (!HIDDEN_SCRIMS.includes(map.scrim_id)) shownMaps.push(map);
  }

  for (const chart of CHARTS) {
    const container = document.querySelector(chart.container);
    container.replaceChildren();
    renderBarChart(container, shownMaps, chart.metric);
  }
  renderFirstDeathChart(document.querySelector("#first-death-chart"), shownMaps);
}

// One bar per map, grouped by scrim. Every bar in the chart shares one
// scale, and the best map in each scrim is highlighted in gold.
function renderBarChart(container, maps, metric) {
  if (!maps.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No stats file uploaded yet. Upload one on the Total Stats tab.";
    container.append(empty);
    return;
  }

  // Find the highest value of all maps; it sets the bar scale.
  let maxValue = 0;
  for (const map of maps) {
    if (map.metrics[metric] > maxValue) maxValue = map.metrics[metric];
  }

  // Group the maps by scrim, keeping the order they came in.
  const groups = new Map();
  for (const map of maps) {
    if (!groups.has(map.scrim_id)) groups.set(map.scrim_id, []);
    groups.get(map.scrim_id).push(map);
  }

  for (const [scrimId, scrimMaps] of groups) {
    const group = document.createElement("div");
    group.className = "chart-scrim";
    const heading = document.createElement("h3");
    // ParserTime scrims are numbers; match logs are grouped by the date they were played.
    heading.textContent = /^\d+$/.test(scrimId) ? `Scrim ${scrimId}` : scrimId;
    group.append(heading);

    // Find the highest value in this scrim; that map gets the gold color.
    let scrimBest = 0;
    for (const map of scrimMaps) {
      if (map.metrics[metric] > scrimBest) scrimBest = map.metrics[metric];
    }

    for (const map of scrimMaps) {
      const value = map.metrics[metric];
      const isBest = value > 0 && value === scrimBest;

      const row = document.createElement("div");
      row.className = isBest ? "chart-row best" : "chart-row";
      const label = document.createElement("span");
      label.className = "chart-map-label";
      label.textContent = `Map ${map.map_id}`;
      const track = document.createElement("div");
      track.className = "chart-track";
      track.setAttribute("aria-hidden", "true");
      const bar = document.createElement("div");
      bar.className = "chart-bar";
      bar.style.width = value > 0 ? `${(value / maxValue) * 100}%` : "0%";
      track.append(bar);
      const result = document.createElement("span");
      result.className = "chart-value";
      result.textContent = formatStatValue(value);
      if (isBest) result.title = `Highest in scrim ${scrimId}`;
      row.append(label, track, result);
      group.append(row);
    }
    container.append(group);
  }
}

// Scatter plot of 1st death % per map, in the order the maps were played,
// with a least-squares line of best fit. Maps with 0% (N/A) are left out.
function renderFirstDeathChart(container, maps) {
  container.replaceChildren();

  const points = [];
  for (const map of maps) {
    const value = parseFloat(map.metrics.first_death_pct);
    if (value > 0) points.push({ map, value });
  }
  if (points.length < 2) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = maps.length
      ? "Need at least two maps with 1st death % to draw a trend."
      : "No stats file uploaded yet. Upload one on the Total Stats tab.";
    container.append(empty);
    return;
  }

  // Least-squares fit: value = slope * index + intercept.
  const n = points.length;
  let sumX = 0, sumY = 0, sumXY = 0, sumXX = 0;
  points.forEach((point, i) => {
    sumX += i; sumY += point.value; sumXY += i * point.value; sumXX += i * i;
  });
  const slope = (n * sumXY - sumX * sumY) / (n * sumXX - sumX * sumX);
  const intercept = (sumY - slope * sumX) / n;

  // Chart geometry.
  const width = 640, height = 260;
  const pad = { top: 16, right: 16, bottom: 36, left: 44 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxValue = Math.max(...points.map((p) => p.value), intercept, intercept + slope * (n - 1));
  const yMax = Math.ceil(maxValue / 5) * 5 || 5;
  const x = (i) => pad.left + (n === 1 ? plotW / 2 : (i / (n - 1)) * plotW);
  const y = (v) => pad.top + plotH - (Math.max(v, 0) / yMax) * plotH;

  const ns = "http://www.w3.org/2000/svg";
  const make = (tag, attrs) => {
    const el = document.createElementNS(ns, tag);
    for (const [key, val] of Object.entries(attrs)) el.setAttribute(key, val);
    return el;
  };

  const svg = make("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "scatter-chart",
    role: "img",
    "aria-label": `1st death % across ${n} maps, trend ${slope >= 0 ? "up" : "down"} ${Math.abs(slope).toFixed(2)} points per map`,
  });

  // Horizontal grid lines and y-axis labels.
  for (let tick = 0; tick <= yMax; tick += yMax / 5) {
    svg.append(make("line", { x1: pad.left, x2: width - pad.right, y1: y(tick), y2: y(tick), class: "scatter-grid" }));
    const label = make("text", { x: pad.left - 8, y: y(tick) + 4, class: "scatter-axis", "text-anchor": "end" });
    label.textContent = `${Math.round(tick)}%`;
    svg.append(label);
  }
  const xLabel = make("text", { x: pad.left + plotW / 2, y: height - 6, class: "scatter-axis", "text-anchor": "middle" });
  xLabel.textContent = "Maps in order played";
  svg.append(xLabel);

  // Line of best fit.
  svg.append(make("line", {
    x1: x(0), y1: y(intercept), x2: x(n - 1), y2: y(intercept + slope * (n - 1)), class: "scatter-fit",
  }));

  // One dot per map, with a hover tooltip.
  points.forEach((point, i) => {
    const dot = make("circle", { cx: x(i), cy: y(point.value), r: 5, class: "scatter-dot" });
    const tip = make("title", {});
    const scrim = /^\d+$/.test(point.map.scrim_id) ? `Scrim ${point.map.scrim_id}` : point.map.scrim_id;
    tip.textContent = `${scrim} · Map ${point.map.map_id}: ${point.value}%`;
    dot.append(tip);
    svg.append(dot);
  });

  const note = document.createElement("p");
  note.className = "scatter-note";
  const direction = slope < 0 ? "down" : "up";
  note.textContent = `Line of best fit: ${direction} ${Math.abs(slope).toFixed(2)} pts per map (from ${intercept.toFixed(1)}% to ${(intercept + slope * (n - 1)).toFixed(1)}%). Lower is better.`;

  container.append(svg, note);
}
