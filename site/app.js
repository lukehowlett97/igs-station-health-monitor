const state = {
  payload: null,
  stations: [],
  sortKey: "status",
  sortDirection: "asc",
};

const elements = {
  totalStations: document.getElementById("totalStations"),
  healthyStations: document.getElementById("healthyStations"),
  staleStations: document.getElementById("staleStations"),
  problemStations: document.getElementById("problemStations"),
  sourceAge: document.getElementById("sourceAge"),
  generatedAt: document.getElementById("generatedAt"),
  networkLatest: document.getElementById("networkLatest"),
  sourceType: document.getElementById("sourceType"),
  searchInput: document.getElementById("searchInput"),
  statusFilter: document.getElementById("statusFilter"),
  stationRows: document.getElementById("stationRows"),
};

function formatDate(value) {
  return value || "-";
}

function formatAge(value) {
  if (value === null || value === undefined) return "-";
  return `${value}d`;
}

function normalize(value) {
  return String(value ?? "").toLowerCase();
}

function stationText(station) {
  return [
    station.station_id,
    station.country_or_region,
    station.receiver,
    station.antenna,
    station.satellite_system,
    station.flags.join(" "),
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

function renderSummary(payload) {
  const { summary } = payload;
  elements.totalStations.textContent = summary.total;
  elements.healthyStations.textContent = summary.healthy;
  elements.staleStations.textContent = summary.stale;
  elements.problemStations.textContent = summary.missing + summary.anomaly;
  elements.sourceAge.textContent = formatAge(payload.source_age_days);
  elements.generatedAt.textContent = payload.generated_at;
  elements.networkLatest.textContent = payload.network_latest_data_date;
  elements.sourceType.textContent = `${payload.source.type}: ${payload.source.value}`;
}

function renderRows() {
  const query = normalize(elements.searchInput.value).trim();
  const status = elements.statusFilter.value;
  const filtered = state.stations
    .filter((station) => status === "all" || station.status === status)
    .filter((station) => !query || stationText(station).includes(query))
    .sort(compareStations);

  if (!filtered.length) {
    elements.stationRows.innerHTML = '<tr><td colspan="9">No stations match the current filters.</td></tr>';
    return;
  }

  elements.stationRows.innerHTML = filtered
    .map((station) => {
      const flags = station.flags.length
        ? station.flags.map((flag) => `<span class="flag">${flag.replaceAll("_", " ")}</span>`).join("")
        : '<span class="muted">None</span>';
      const rt = station.has_realtime ? "Yes" : "No";
      return `
        <tr>
          <td class="mono">${station.station_id}</td>
          <td>${station.country_or_region || "-"}</td>
          <td>${formatDate(station.last_data)}</td>
          <td>${formatAge(station.data_age_days)}</td>
          <td><span class="status status--${station.status}">${station.status}</span></td>
          <td><div class="flag-list">${flags}</div></td>
          <td>${rt}</td>
          <td>${station.receiver || "-"}</td>
          <td>${station.antenna || "-"}</td>
        </tr>
      `;
    })
    .join("");
}

async function loadData() {
  const response = await fetch("data/station-health.json", { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Failed to load station-health.json: ${response.status}`);
  }
  const payload = await response.json();
  state.payload = payload;
  state.stations = payload.stations || [];
  renderSummary(payload);
  renderRows();
}

elements.searchInput.addEventListener("input", renderRows);
elements.statusFilter.addEventListener("change", renderRows);

document.querySelectorAll("[data-sort]").forEach((button) => {
  button.addEventListener("click", () => {
    const key = button.dataset.sort;
    if (state.sortKey === key) {
      state.sortDirection = state.sortDirection === "asc" ? "desc" : "asc";
    } else {
      state.sortKey = key;
      state.sortDirection = "asc";
    }
    renderRows();
  });
});

loadData().catch((error) => {
  elements.stationRows.innerHTML = `<tr><td colspan="9">${error.message}</td></tr>`;
});
