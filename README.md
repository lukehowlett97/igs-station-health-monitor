# IGS Station Health Monitor

A static GNSS observability dashboard built from public IGS station metadata and sanitized observation-derived metrics where available.

Public IGS metadata -> health/freshness classification -> sanitized observation metrics -> static dashboard -> deployed demo.

This is a small public proof project. The default fallback is metadata/freshness-based: it does not fetch or publish raw live RINEX observation files, and it does not run a database, API, scheduler, or always-on monitoring service. When local GNSS Observatory/rnx_tool summary artifacts are present, a static exporter reads the already-generated metrics and writes sanitized JSON for richer station health, anomaly, trend, and network views.

## Portfolio Demo Mode

`make build-data` also produces the default portfolio view: a fixed-seed, deterministic synthetic IGS-style network of 250 stations. It is intentionally demonstration data layered over the observability UI, not a claim of live operational telemetry. The export includes realistic global clustering, health bands, constellation availability, incidents, and 14 days of replay/history so the deployed site remains fully static. The metadata-only JSON is still generated first and remains the safe fallback when the richer static artifacts are not present.

- GitHub: <https://github.com/lukehowlett97/igs-station-health-monitor>
- Live demo: <https://igs-health.techlett.xyz>
- Proof pack: <https://cv.techlett.xyz>

## This Demo Proves

- Public technical data ingestion
- Data quality checks
- Station health classification
- Observation-derived KPI export
- Static dashboard generation
- Deployable observability surface

## Build Data

From this directory:

```bash
make build-data
```

By default the builder reads:

```text
fixtures/sample_igs_network.json
```

To build from a local public IGS metadata snapshot, pass it explicitly:

```bash
python3 build_health_data.py --source /path/to/IGSNetwork.json
```

To use a live public JSON source later:

```bash
IGS_NETWORK_URL=https://example.org/IGSNetwork.json make build-data
```

The generated file is:

```text
site/data/station-health.json
```

## Export Observation Metrics

If existing GNSS Observatory/rnx_tool summary artifacts are available, export safe static JSON:

```bash
python3 export_observability_data.py --metrics-dir /path/to/rnx_tool/data/metrics
```

The exporter reads generated summary files such as:

```text
station_day_summary.parquet or station_day_summary.csv
station_summary.parquet or station_summary.csv
network_day_summary.parquet or network_day_summary.csv
```

It writes:

```text
site/data/stations-latest.json
site/data/stations-summary.json
site/data/network-history.json
site/data/network-movers.json
site/data/station-history/<station>.json
```

These files contain derived scores, issue flags, trend labels, and summary metrics only. Raw RINEX files, local source datasets, local file paths from observations, secrets, and `.env` files are not included.

If no metrics directory is found, the site remains in metadata-only mode.

## Build Deployable Site

The VPS deployment repo expects a build command that writes to `dist/`:

```bash
npm run build
```

This regenerates `site/data/station-health.json` from the configured metadata source and copies the static site into `dist/`.
If `OBSERVABILITY_METRICS_DIR` or `GNSS_METRICS_DIR` points at generated rnx_tool metrics, the build also emits the richer observation JSON files before copying to `dist/`.

## Run Locally

```bash
make run-local
```

Open:

```text
http://localhost:8088
```

Use `PORT=8090 make run-local` to choose another port.

## Deploy To VPS

Deployment is managed by the separate VPS repository. This standalone repo only produces `dist/`.

```bash
cd ~/code/projects/vps_stuff
make deploy-igs-health
```

Manual rsync deployment is still available for one-off use:

```bash
DEPLOY_HOST=<user@host> DEPLOY_PATH=<static-root-for-igs-health.techlett.xyz> make deploy
rsync -az --delete site/ "$DEPLOY_HOST:$DEPLOY_PATH/"
```

Linking this demo from `cv.techlett.xyz` is a separate proof-pack/navigation change.

## Health Rules

### Metadata Mode

The monitor uses `LastData` values from the IGS metadata. It computes the latest station data date across the network, then compares each station against that date.

- `healthy`: latest data is within 2 days of the network latest date and key metadata is present.
- `stale`: latest data is 3-14 days behind the network latest date.
- `missing`: no valid latest data date.
- `anomaly`: more than 14 days behind, missing coordinates, missing receiver, or missing antenna.

Flags include missing/stale data, no real-time stream, missing receiver, missing antenna, missing coordinates, and lagging product metadata.

### Observation-Metrics Mode

When generated metrics are present, the dashboard uses the Observatory Health Index (OHI) and component scores from the existing GNSS pipeline:

- coverage: epoch completeness and satellite count
- signal: SNR, pseudorange nulls, and LLI/cycle-slip indicators
- atmosphere: tropospheric/ionospheric plausibility checks
- geometry: elevation distribution and constellation visibility
- validation: pass/warn/fail quality status

The static dashboard then adds degraded/critical counts, biggest movers, newest anomaly, worst station, station detail panels, and network history. This is still static export, not a hosted API.

## Tests

```bash
make test
```
