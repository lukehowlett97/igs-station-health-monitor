const state = {
  mode: "metadata",
  metadataPayload: null,
  observationPayload: null,
  networkHistory: [],
  movers: [],
  stations: [],
  selectedStation: null,
  sortKey: "health_score",
  sortDirection: "asc",
};

const elements = {
  modeDescription: document.getElementById("modeDescription"),
  modeBadge: document.getElementById("modeBadge"),
  totalStations: document.getElementById("totalStations"),
  healthyStations: document.getElementById("healthyStations"),
  degradedStations: document.getElementById("degradedStations"),
  criticalStations: document.getElementById("criticalStations"),
  averageOhi: document.getElementById("averageOhi"),
  generatedAt: document.getElementById("generatedAt"),
  networkLatest: document.getElementById("networkLatest"),
  sourceType: document.getElementById("sourceType"),
  warnMetricLabel: document.getElementById("warnMetricLabel"),
  badMetricLabel: document.getElementById("badMetricLabel"),
  scoreMetricLabel: document.getElementById("scoreMetricLabel"),
  latestLabel: document.getElementById("latestLabel"),
  searchInput: document.getElementById("searchInput"),
  statusFilter: document.getElementById("statusFilter"),
  stationRows: document.getElementById("stationRows"),
  insights: document.getElementById("observabilityInsights"),
  moversList: document.getElementById("moversList"),
  networkChart: document.getElementById("networkChart"),
  focusCards: document.getElementById("focusCards"),
  drawer: document.getElementById("stationDrawer"),
  drawerContent: document.getElementById("drawerContent"),
  drawerClose: document.getElementById("drawerClose"),
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatDate(value) {
  return value || "-";
}

function formatAge(value) {
  if (value === null || value === undefined) return "-";
  return `${value}d`;
}

function formatScore(value) {
  if (value === null || value === undefined) return "-";
  return Number(value).toFixed(Number.isInteger(Number(value)) ? 0 : 1);
}

function normalize(value) {
  return String(value ?? "").toLowerCase();
}

function stationId(station) {
  return station.station || station.station_id || "";
}

function stationStatus(station) {
  return state.mode === "observation" ? station.health_band : station.status;
}

function stationText(station) {
  return [
    stationId(station),
    station.region,
    station.country_or_region,
    station.receiver,
    station.antenna,
    station.satellite_system,
    station.diagnosis_headline,
    station.action_hint,
    (station.issue_flags || station.flags || []).join(" "),
  ]
    .join(" ")
    .toLowerCase();
}

function compareStations(a, b) {
  const key = state.sortKey;
  const av = a[key];
  const bv = b[key];
  const modifier = state.sortDirection === "asc" ? 1 : -1;

  if (typeof av === "number" || typeof bv === "number") {
    return ((av ?? Number.POSITIVE_INFINITY) - (bv ?? Number.POSITIVE_INFINITY)) * modifier;
  }
  return normalize(av).localeCompare(normalize(bv)) * modifier;
}

function mapSortKey(key) {
  if (state.mode !== "observation") return key;
  return {
    station_id: "station",
    country_or_region: "region",
    last_data: "date",
    data_age_days: "ohi",
    status: "health_band",
    has_realtime: "diagnosis_headline",
  }[key] || key;
}

async function fetchJson(path, required = false) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) {
    if (required) throw new Error(`Failed to load ${path}: ${response.status}`);
    return null;
  }
  return response.json();
}

function renderSummary() {
  if (state.mode === "observation") {
    const { summary } = state.observationPayload;
    elements.modeDescription.textContent =
      "A static observability dashboard built from sanitized observation-derived GNSS metrics, with metadata freshness fallback.";
    elements.modeBadge.textContent = "Observation metrics";
    elements.warnMetricLabel.textContent = "Degraded";
    elements.badMetricLabel.textContent = "Critical";
    elements.scoreMetricLabel.textContent = "Average OHI";
    elements.latestLabel.textContent = "Latest metric day";
    elements.totalStations.textContent = summary.total;
    elements.healthyStations.textContent = summary.healthy;
    elements.degradedStations.textContent = summary.degraded;
    elements.criticalStations.textContent = summary.critical;
    elements.averageOhi.textContent = formatScore(summary.average_ohi);
    elements.generatedAt.textContent = state.observationPayload.generated_at;
    elements.networkLatest.textContent = summary.latest_date || "-";
    elements.sourceType.textContent = "sanitized static metrics";
    elements.insights.hidden = false;
    renderMovers();
    renderNetworkChart();
    renderFocusCards();
    return;
  }

  const { summary } = state.metadataPayload;
  elements.modeDescription.textContent =
    "A static metadata/freshness dashboard built from public IGS station metadata. Observation metrics were not found for this build.";
  elements.modeBadge.textContent = "Metadata freshness";
  elements.warnMetricLabel.textContent = "Stale";
  elements.badMetricLabel.textContent = "Missing/anomaly";
  elements.scoreMetricLabel.textContent = "Source age";
  elements.latestLabel.textContent = "Network latest data";
  elements.totalStations.textContent = summary.total;
  elements.healthyStations.textContent = summary.healthy;
  elements.degradedStations.textContent = summary.stale;
  elements.criticalStations.textContent = summary.missing + summary.anomaly;
  elements.averageOhi.textContent = formatAge(state.metadataPayload.source_age_days);
  elements.generatedAt.textContent = state.metadataPayload.generated_at;
  elements.networkLatest.textContent = state.metadataPayload.network_latest_data_date;
  elements.sourceType.textContent = `${state.metadataPayload.source.type}: ${state.metadataPayload.source.value}`;
  elements.insights.hidden = true;
}

function renderFlags(flags) {
  const values = flags || [];
  if (!values.length) return '<span class="muted">None</span>';
  return values.map((flag) => `<span class="flag">${escapeHtml(String(flag).replaceAll("_", " "))}</span>`).join("");
}

function renderRows() {
  const query = normalize(elements.searchInput.value).trim();
  const status = elements.statusFilter.value;
  const filtered = state.stations
    .filter((station) => status === "all" || stationStatus(station) === status)
    .filter((station) => !query || stationText(station).includes(query))
    .sort(compareStations);

  if (!filtered.length) {
    elements.stationRows.innerHTML = '<tr><td colspan="9">No stations match the current filters.</td></tr>';
    return;
  }

  if (state.mode === "observation") {
    elements.stationRows.innerHTML = filtered
      .map((station) => `
        <tr class="click-row" data-station="${escapeHtml(station.station)}">
          <td class="mono">${escapeHtml(station.station)}</td>
          <td>${escapeHtml(station.region || "-")}</td>
          <td>${formatDate(station.date)}</td>
          <td>${formatScore(station.ohi)}</td>
          <td><span class="status status--${escapeHtml(station.health_band)}">${escapeHtml(station.health_band)}</span></td>
          <td><div class="flag-list">${renderFlags(station.issue_flags)}</div></td>
          <td>${escapeHtml(station.diagnosis_headline || "-")}</td>
          <td>${escapeHtml(station.action_hint || "-")}</td>
          <td>${formatScore(station.health_change_1d)}</td>
        </tr>
      `)
      .join("");
    document.querySelectorAll(".click-row").forEach((row) => {
      row.addEventListener("click", () => openDrawer(row.dataset.station));
    });
    return;
  }

  elements.stationRows.innerHTML = filtered
    .map((station) => {
      const rt = station.has_realtime ? "Yes" : "No";
      return `
        <tr>
          <td class="mono">${escapeHtml(station.station_id)}</td>
          <td>${escapeHtml(station.country_or_region || "-")}</td>
          <td>${formatDate(station.last_data)}</td>
          <td>${formatAge(station.data_age_days)}</td>
          <td><span class="status status--${escapeHtml(station.status)}">${escapeHtml(station.status)}</span></td>
          <td><div class="flag-list">${renderFlags(station.flags)}</div></td>
          <td>${rt}</td>
          <td>${escapeHtml(station.receiver || "-")}</td>
          <td>${escapeHtml(station.antenna || "-")}</td>
        </tr>
      `;
    })
    .join("");
}

function metricLine(label, value) {
  return `<div class="metric-line"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value ?? "-")}</strong></div>`;
}

function renderMovers() {
  const movers = state.movers.slice(0, 6);
  elements.moversList.innerHTML = movers.length
    ? movers
        .map((station) => `
          <button class="list-row" type="button" data-station="${escapeHtml(station.station)}">
            <span><strong>${escapeHtml(station.station)}</strong>${escapeHtml(station.diagnosis_headline || "")}</span>
            <b>${formatScore(station.health_change_1d)}</b>
          </button>
        `)
        .join("")
    : '<div class="empty">No day-over-day mover data in this export.</div>';
  elements.moversList.querySelectorAll("[data-station]").forEach((row) => {
    row.addEventListener("click", () => openDrawer(row.dataset.station));
  });
}

function renderFocusCards() {
  const { worst_station: worst, newest_anomaly: anomaly } = state.observationPayload.summary;
  const cards = [];
  if (worst) {
    cards.push(`
      <button class="focus-card" type="button" data-station="${escapeHtml(worst.station)}">
        <span>Worst station</span>
        <strong>${escapeHtml(worst.station)} · OHI ${formatScore(worst.ohi)}</strong>
        <small>${escapeHtml(worst.diagnosis_headline || "")}</small>
      </button>
    `);
  }
  if (anomaly) {
    cards.push(`
      <button class="focus-card" type="button" data-station="${escapeHtml(anomaly.station)}">
        <span>Newest anomaly</span>
        <strong>${escapeHtml(anomaly.station)} · ${escapeHtml(anomaly.anomaly_severity)}</strong>
        <small>${escapeHtml(anomaly.diagnosis_headline || "")}</small>
      </button>
    `);
  }
  elements.focusCards.innerHTML = cards.join("") || '<div class="empty">No active anomaly in this export.</div>';
  elements.focusCards.querySelectorAll("[data-station]").forEach((row) => {
    row.addEventListener("click", () => openDrawer(row.dataset.station));
  });
}

function renderNetworkChart() {
  const history = state.networkHistory.slice(-30);
  if (!history.length) {
    elements.networkChart.innerHTML = '<div class="empty">No network history artifact in this export.</div>';
    return;
  }
  const width = 640;
  const height = 190;
  const pad = 26;
  const scores = history.map((row) => Number(row.avg_health_score || 0));
  const maxScore = Math.max(100, ...scores);
  const minScore = Math.min(0, ...scores);
  const x = (index) => pad + (index / Math.max(1, history.length - 1)) * (width - pad * 2);
  const y = (score) => height - pad - ((score - minScore) / Math.max(1, maxScore - minScore)) * (height - pad * 2);
  const points = history.map((row, index) => `${x(index)},${y(Number(row.avg_health_score || 0))}`).join(" ");
  const latest = history[history.length - 1];
  elements.networkChart.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" aria-hidden="true">
      <line x1="${pad}" y1="${height - pad}" x2="${width - pad}" y2="${height - pad}" class="axis" />
      <line x1="${pad}" y1="${pad}" x2="${pad}" y2="${height - pad}" class="axis" />
      <polyline points="${points}" class="chart-line" />
      ${history
        .map((row, index) => `<circle cx="${x(index)}" cy="${y(Number(row.avg_health_score || 0))}" r="3" class="chart-dot" />`)
        .join("")}
    </svg>
    <div class="chart-caption">
      Latest ${escapeHtml(latest.date)} · avg OHI ${formatScore(latest.avg_health_score)} · degraded ${latest.degraded_count} · critical ${latest.critical_count}
    </div>
  `;
}

async function openDrawer(stationIdValue) {
  if (state.mode !== "observation") return;
  const station = state.stations.find((item) => item.station === stationIdValue);
  if (!station) return;
  state.selectedStation = station;

  let history = [];
  const payload = await fetchJson(`data/station-history/${encodeURIComponent(station.station)}.json`);
  if (payload && Array.isArray(payload.history)) history = payload.history.slice(-14);

  elements.drawerContent.innerHTML = `
    <h2>${escapeHtml(station.station)}</h2>
    <p class="drawer-subtitle">${escapeHtml(station.diagnosis_headline || "No diagnosis headline")}</p>
    <div class="drawer-grid">
      ${metricLine("OHI", formatScore(station.ohi))}
      ${metricLine("Status", station.health_band)}
      ${metricLine("Date", station.date)}
      ${metricLine("Action", station.action_hint)}
    </div>
    <h3>Score Components</h3>
    <div class="score-bars">
      ${scoreBar("Coverage", station.coverage_score)}
      ${scoreBar("Signal", station.signal_score)}
      ${scoreBar("Atmosphere", station.atmosphere_score)}
      ${scoreBar("Geometry", station.geometry_score)}
      ${scoreBar("Validation", station.validation_score)}
    </div>
    <h3>Raw Metrics</h3>
    <div class="drawer-grid">
      ${metricLine("Epochs", station.n_epochs)}
      ${metricLine("Satellites", station.n_satellites)}
      ${metricLine("Mean SNR", station.mean_snr_dbhz)}
      ${metricLine("Tropo delay", station.mean_tropo_delay_m)}
      ${metricLine("Low elevation %", station.pct_low_elevation)}
      ${metricLine("LLI count", station.lli_nonzero_count)}
    </div>
    <h3>Signals</h3>
    <div class="flag-list">${renderFlags([...(station.issue_flags || []), ...(station.recent_trend_labels || [])])}</div>
    <h3>Recent History</h3>
    <div class="mini-history">
      ${history.length ? history.map((item) => `<span style="height:${Math.max(8, item.ohi || 0)}%" title="${escapeHtml(item.date)} OHI ${formatScore(item.ohi)}"></span>`).join("") : '<div class="empty">No station history file found.</div>'}
    </div>
  `;
  elements.drawer.hidden = false;
}

function scoreBar(label, value) {
  const score = Math.max(0, Math.min(100, Number(value || 0)));
  return `
    <div class="score-bar">
      <div><span>${escapeHtml(label)}</span><strong>${formatScore(value)}</strong></div>
      <i><b style="width:${score}%"></b></i>
    </div>
  `;
}

function closeDrawer() {
  elements.drawer.hidden = true;
  elements.drawerContent.innerHTML = "";
}

async function loadData() {
  const metadataPayload = await fetchJson("data/station-health.json", true);
  const observationPayload = await fetchJson("data/stations-latest.json");
  const networkPayload = await fetchJson("data/network-history.json");
  const moversPayload = await fetchJson("data/network-movers.json");

  state.metadataPayload = metadataPayload;
  state.observationPayload = observationPayload;
  state.networkHistory = networkPayload?.history || [];
  state.movers = moversPayload?.movers || [];

  if (observationPayload?.mode === "observation_metrics" && observationPayload.stations?.length) {
    state.mode = "observation";
    state.stations = observationPayload.stations;
    state.sortKey = "health_score";
    state.sortDirection = "asc";
  } else {
    state.mode = "metadata";
    state.stations = metadataPayload.stations || [];
    state.sortKey = "status";
    state.sortDirection = "asc";
  }

  renderSummary();
  renderRows();
}

elements.searchInput.addEventListener("input", renderRows);
elements.statusFilter.addEventListener("change", renderRows);
elements.drawerClose.addEventListener("click", closeDrawer);

document.querySelectorAll("[data-sort]").forEach((button) => {
  button.addEventListener("click", () => {
    const mappedKey = mapSortKey(button.dataset.sort);
    if (state.sortKey === mappedKey) {
      state.sortDirection = state.sortDirection === "asc" ? "desc" : "asc";
    } else {
      state.sortKey = mappedKey;
      state.sortDirection = "asc";
    }
    renderRows();
  });
});

loadData().catch((error) => {
  elements.stationRows.innerHTML = `<tr><td colspan="9">${escapeHtml(error.message)}</td></tr>`;
});
