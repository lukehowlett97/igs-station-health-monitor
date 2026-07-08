# IGS Station Health Monitor

A static metadata/freshness dashboard built from public IGS station metadata.

Public IGS metadata -> health/freshness classification -> static dashboard -> deployed demo.

This is a small public proof project. Version 1 is metadata/freshness-based: it does not fetch or parse live RINEX observation files yet, and it does not run a database, API, scheduler, or always-on monitoring service. A Python build step reads station metadata, classifies freshness and data quality, writes JSON, and a static dashboard renders that JSON.

- GitHub: <https://github.com/lukehowlett97/igs-station-health-monitor>
- Live demo: <https://igs-health.techlett.xyz>
- Proof pack: <https://cv.techlett.xyz>

## This Demo Proves

- Public technical data ingestion
- Data quality checks
- Station health classification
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

## Build Deployable Site

The VPS deployment repo expects a build command that writes to `dist/`:

```bash
npm run build
```

This regenerates `site/data/station-health.json` from the configured metadata source and copies the static site into `dist/`.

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

The monitor uses `LastData` values from the IGS metadata. It computes the latest station data date across the network, then compares each station against that date.

- `healthy`: latest data is within 2 days of the network latest date and key metadata is present.
- `stale`: latest data is 3-14 days behind the network latest date.
- `missing`: no valid latest data date.
- `anomaly`: more than 14 days behind, missing coordinates, missing receiver, or missing antenna.

Flags include missing/stale data, no real-time stream, missing receiver, missing antenna, missing coordinates, and lagging product metadata.

## Tests

```bash
make test
```
