const $ = (id) => document.getElementById(id);
const state = { data: null, history: [], index: 0, tab: "overview", timer: null };
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;" })[c]);
const score = (v) => Number(v).toFixed(1);

function marker(station) {
  const x = ((station.longitude + 180) / 360) * 100, y = ((90 - station.latitude) / 180) * 100;
  const snapshot = station.timeline?.[state.index] || station;
  return `<button class="marker ${snapshot.health_band}" style="left:${x}%;top:${y}%" title="${esc(station.station)} · ${score(snapshot.health_score)}" data-station="${esc(station.station)}"></button>`;
}
function renderMap() {
  $("worldMap").innerHTML = `<div class="graticule"></div>${state.data.stations.map(marker).join("")}`;
  document.querySelectorAll(".marker").forEach((el) => el.onclick = () => openDrawer(el.dataset.station));
}
function renderKpis() {
  const s = state.data.summary, h = state.history[state.index] || state.history.at(-1);
  $("totalStations").textContent = s.total; $("averageOhi").textContent = `${score(h.avg_health_score)}%`;
  $("degradedStations").textContent = h.degraded_count; $("criticalStations").textContent = h.critical_count;
  $("alerts24h").textContent = s.alerts_24h; $("availability").textContent = typeof s.availability_pct === "number" ? `${s.availability_pct}%` : "—";
  $("latestUpdate").textContent = `LATEST UPDATE · ${s.latest_date} 12:00 UTC`;
  $("timelineDate").textContent = h.date;
}
function list(items, render) { return `<div class="list">${items.map(render).join("")}</div>`; }
function renderTab() {
  const d = state.data, content = $("tabContent");
  if (state.tab === "overview") content.innerHTML = `<h3>Network insights</h3>${list(d.insights, (x) => `<p class="insight">${esc(x)}</p>`)}<h3>Worst stations</h3>${list(d.stations.slice().sort((a,b)=>a.health_score-b.health_score).slice(0,5), stationLine)}`;
  if (state.tab === "network") content.innerHTML = `<h3>Regional health</h3>${list(d.regional_summary, (r) => `<div class="line"><span>${esc(r.region)} <small>${r.stations} stations</small></span><b>${score(r.health)}%</b></div>`)}<h3>Constellation health</h3>${list(Object.entries(d.constellation_health), ([n,v]) => `<div class="line"><span>${n} <small>${v.satellites} observed</small></span><b>${v.availability_pct}%</b></div>`)}`;
  if (state.tab === "incidents") content.innerHTML = `<h3>Current incident feed</h3>${list(d.incidents, (i) => `<button class="incident ${i.severity}" data-station="${esc(i.station)}"><b>${esc(i.station)}</b><span>${esc(i.message)}</span><small>${i.time}</small></button>`)}<h3>Biggest 24h movers</h3>${list(d.stations.slice().sort((a,b)=>Math.abs(b.health_change_1d)-Math.abs(a.health_change_1d)).slice(0,5), stationLine)}`;
  content.querySelectorAll("[data-station]").forEach((el) => el.onclick = () => openDrawer(el.dataset.station));
}
function stationLine(s) { return `<button class="line station-line" data-station="${esc(s.station)}"><span><b>${esc(s.station)}</b><small>${esc(s.region)}</small></span><b class="${s.health_band}">${score(s.health_score)}%</b></button>`; }
function renderRows() {
  const q = $("searchInput").value.toLowerCase(); const rows = state.data.stations.filter((s) => `${s.station} ${s.region} ${s.issue_flags.join(" ")}`.toLowerCase().includes(q));
  $("stationRows").innerHTML = rows.map((s) => `<tr data-station="${esc(s.station)}"><td><b>${esc(s.station)}</b><small>${esc(s.name)}</small></td><td>${esc(s.region)}</td><td>${score(s.health_score)}%</td><td><span class="badge ${s.health_band}">${s.health_band}</span></td><td>${s.availability_pct}%</td><td>${esc(s.recent_anomaly)}</td></tr>`).join("");
  document.querySelectorAll("#stationRows tr").forEach((el) => el.onclick = () => openDrawer(el.dataset.station));
}
async function openDrawer(id) {
  const s = state.data.stations.find((x) => x.station === id); if (!s) return;
  let hist = [];
  // History is fetched on demand to keep the initial 250-point map light.
  try { hist = (await (await fetch(`data/station-history/${encodeURIComponent(id)}.json`)).json()).history; } catch (_) { hist = []; }
  const bars = hist.map((x) => `<i style="height:${Math.max(8,x.health_score)}%" title="${x.date}: ${x.health_score}"></i>`).join("");
  $("drawerContent").innerHTML = `<p class="eyebrow">STATION DRILL-DOWN</p><h2>${esc(s.station)}</h2><p>${esc(s.name)} · ${esc(s.region)}</p><div class="detail-grid"><div>Health<b>${score(s.health_score)}%</b></div><div>Status<b class="${s.health_band}">${s.health_band}</b></div><div>Availability<b>${s.availability_pct ?? "—"}%</b></div><div>Satellites<b>${s.n_satellites ?? "—"}</b></div></div><h3>Why this status</h3><p>${esc(s.recent_anomaly)}. ${esc(s.action_hint)}.</p><h3>Issue tags</h3><p>${s.issue_flags.length ? s.issue_flags.map((x)=>`<span class="tag">${esc(x)}</span>`).join(" ") : "No active issue tags"}</p><h3>Constellations</h3>${Object.entries(s.constellations || {}).map(([n,v])=>`<div class="line"><span>${n}</span><b>${v.availability_pct}% · ${v.satellites} sats</b></div>`).join("") || "No constellation metrics in metadata mode."}<h3>14-day health history</h3><div class="spark">${bars || "No observation history in metadata mode."}</div>`;
  $("stationDrawer").hidden = false;
}
function setIndex(i) { state.index = Number(i); $("timeline").value = state.index; renderKpis(); renderMap(); }
async function init() {
  const metadata = await fetch("data/station-health.json").then(r=>r.json());
  const observation = await fetch("data/stations-latest.json").then(r=>r.ok ? r.json() : null);
  const historyPayload = await fetch("data/network-history.json").then(r=>r.ok ? r.json() : null);
  if (observation?.stations?.length) state.data = observation;
  else {
    const stations = (metadata.stations || []).map((s) => ({ station:s.station_id, name:s.station_id, region:s.country_or_region || "Unknown", latitude:s.latitude, longitude:s.longitude, health_score:s.status === "healthy" ? 90 : s.status === "stale" ? 68 : 42, health_band:s.status === "healthy" ? "healthy" : s.status === "stale" ? "degraded" : "critical", availability_pct:null, n_satellites:null, issue_flags:s.flags || [], recent_anomaly:"Metadata freshness classification", action_hint:"Review metadata and source freshness", constellations:{} }));
    const counts = { healthy:stations.filter(s=>s.health_band==="healthy").length, degraded:stations.filter(s=>s.health_band==="degraded").length, critical:stations.filter(s=>s.health_band==="critical").length };
    state.data = { stations, summary:{ total:stations.length, ...counts, average_ohi:0, alerts_24h:counts.degraded+counts.critical, availability_pct:"—", latest_date:metadata.network_latest_data_date }, regional_summary:[], constellation_health:{}, incidents:[], insights:["Metadata-only fallback is active."] };
    $("modeDescription").textContent = "Metadata freshness fallback · observation export unavailable";
  }
  state.history = historyPayload?.history?.length ? historyPayload.history : [{ date:state.data.summary.latest_date, avg_health_score:state.data.summary.average_ohi, degraded_count:state.data.summary.degraded, critical_count:state.data.summary.critical }];
  state.index = state.history.length - 1; $("timeline").max = state.index; setIndex(state.index); renderTab(); renderRows();
  document.querySelectorAll(".tab").forEach(b => b.onclick=()=>{ document.querySelector(".tab.active").classList.remove("active"); b.classList.add("active"); state.tab=b.dataset.tab; renderTab(); });
}
$("timeline").oninput = (e)=>setIndex(e.target.value); $("latest").onclick=()=>setIndex(state.history.length-1); $("play").onclick=()=>{ clearInterval(state.timer); state.index=0; state.timer=setInterval(()=>{setIndex(state.index+1); if(state.index>=state.history.length-1) clearInterval(state.timer)}, 500); }; $("searchInput").oninput=renderRows; $("drawerClose").onclick=()=>$("stationDrawer").hidden=true;
init().catch((e)=>$("worldMap").textContent=`Unable to load dashboard data: ${e.message}`);
