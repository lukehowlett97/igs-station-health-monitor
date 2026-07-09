#!/usr/bin/env python3
"""Build the deployable static site into dist/."""

from __future__ import annotations

import shutil
from pathlib import Path

from build_health_data import DEFAULT_OUTPUT, build_payload, load_source_rows, parse_args, write_payload
from export_observability_data import export_observability, discover_metrics_dir


ROOT = Path(__file__).resolve().parent
SITE_DIR = ROOT / "site"
DIST_DIR = ROOT / "dist"
SITE_DATA_DIR = SITE_DIR / "data"


OBSERVABILITY_OUTPUTS = [
    SITE_DATA_DIR / "stations-latest.json",
    SITE_DATA_DIR / "stations-summary.json",
    SITE_DATA_DIR / "network-history.json",
    SITE_DATA_DIR / "network-movers.json",
]


def clean_observability_outputs() -> None:
    for path in OBSERVABILITY_OUTPUTS:
        path.unlink(missing_ok=True)
    station_history = SITE_DATA_DIR / "station-history"
    if station_history.exists():
        shutil.rmtree(station_history)


def main() -> int:
    args = parse_args()
    rows, source = load_source_rows(args.source, args.source_url)
    payload = build_payload(rows, source)
    write_payload(payload, DEFAULT_OUTPUT)
    clean_observability_outputs()

    metrics_dir = discover_metrics_dir()
    if metrics_dir is not None:
        export_result = export_observability(metrics_dir, SITE_DATA_DIR, DEFAULT_OUTPUT)
        if export_result["mode"] == "observation_metrics":
            print(
                "Exported observation-derived JSON "
                f"for {export_result['stations']} stations"
            )

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    shutil.copytree(SITE_DIR, DIST_DIR)

    print(f"Built {DIST_DIR} with {payload['summary']['total']} stations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
