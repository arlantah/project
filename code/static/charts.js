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
}

// One bar per map, grouped by scrim. Every bar shares one scale, and the
// map(s) with the highest value are highlighted in gold.
function renderBarChart(container, maps, metric) {
  if (!maps.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No stats file uploaded yet. Upload one on the Total Stats tab.";
    container.append(empty);
    return;
  }

  // Find the highest value; it sets the bar scale and gets the gold color.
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
    heading.textContent = `Scrim ${scrimId}`;
    group.append(heading);

    for (const map of scrimMaps) {
      const value = map.metrics[metric];
      const isBest = value > 0 && value === maxValue;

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
      if (isBest) result.title = "Highest of all maps";
      row.append(label, track, result);
      group.append(row);
    }
    container.append(group);
  }
}
