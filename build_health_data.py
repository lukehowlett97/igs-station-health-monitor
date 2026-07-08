#!/usr/bin/env python3
"""Build static station health JSON from public IGS station metadata."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT / "fixtures" / "sample_igs_network.json"
FALLBACK_SOURCE = ROOT / "fixtures" / "sample_igs_network.json"
DEFAULT_OUTPUT = ROOT / "site" / "data" / "station-health.json"

STALE_DAYS = 3
ANOMALY_DAYS = 14
PRODUCT_LAG_DAYS = 7


def parse_iso_date(value: Any) -> date | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def load_igs_network(path: str | Path) -> dict[str, dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError("IGS station metadata must be a keyed station dictionary")
    return payload


def load_source_rows(source_path: Path, source_url: str | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    if source_url:
        request = Request(source_url, headers={"User-Agent": "igs-station-health-monitor/0.1"})
        with urlopen(request, timeout=60) as response:
            payload = response.read()
        with tempfile.NamedTemporaryFile("wb", delete=False) as handle:
            handle.write(payload)
            temp_path = Path(handle.name)
        try:
            rows = load_igs_network(temp_path)
        finally:
            temp_path.unlink(missing_ok=True)
        return rows, {"type": "url", "value": source_url}

    if source_path.exists():
        return load_igs_network(source_path), {"type": "file", "value": str(source_path)}

    return load_igs_network(FALLBACK_SOURCE), {
        "type": "fallback_fixture",
        "value": str(FALLBACK_SOURCE),
        "missing_primary": str(source_path),
    }


def _latest_product_date(row: dict[str, Any]) -> date | None:
    products = row.get("Product") or {}
    dates: list[date] = []
    if not isinstance(products, dict):
        return None
    for product_group in products.values():
        if not isinstance(product_group, dict):
            continue
        for value in product_group.values():
            parsed = parse_iso_date(value)
            if parsed is not None:
                dates.append(parsed)
    return max(dates) if dates else None


def _has_coordinates(row: dict[str, Any]) -> bool:
    for key in ("Latitude", "Longitude"):
        value = row.get(key)
        if value is None or str(value).strip() == "":
            return False
        try:
            float(value)
        except ValueError:
            return False
    return True


def classify_station(
    station_id: str,
    row: dict[str, Any],
    network_latest_data_date: date,
) -> dict[str, Any]:
    last_data = parse_iso_date(row.get("LastData"))
    receiver = row.get("Receiver") if isinstance(row.get("Receiver"), dict) else {}
    antenna = row.get("Antenna") if isinstance(row.get("Antenna"), dict) else {}
    realtime = row.get("RealTime") if isinstance(row.get("RealTime"), dict) else {}
    product_date = _latest_product_date(row)

    data_age_days = None if last_data is None else (network_latest_data_date - last_data).days
    product_age_days = None if product_date is None else (network_latest_data_date - product_date).days

    flags: list[str] = []
    if last_data is None:
        flags.append("missing_last_data")
    elif data_age_days is not None and data_age_days >= STALE_DAYS:
        flags.append("stale_last_data")
    if not realtime:
        flags.append("no_realtime_stream")
    if not receiver.get("Name"):
        flags.append("missing_receiver")
    if not antenna.get("Name"):
        flags.append("missing_antenna")
    if not _has_coordinates(row):
        flags.append("missing_coordinates")
    if product_date is None or (product_age_days is not None and product_age_days > PRODUCT_LAG_DAYS):
        flags.append("product_lag")

    if last_data is None:
        status = "missing"
    elif (
        data_age_days is not None
        and data_age_days > ANOMALY_DAYS
        or "missing_coordinates" in flags
        or "missing_receiver" in flags
        or "missing_antenna" in flags
    ):
        status = "anomaly"
    elif data_age_days is not None and data_age_days >= STALE_DAYS:
        status = "stale"
    else:
        status = "healthy"

    return {
        "station_id": station_id,
        "station_prefix": station_id[:4].upper(),
        "country_or_region": row.get("CountryOrRegion") or "",
        "latitude": _safe_float(row.get("Latitude")),
        "longitude": _safe_float(row.get("Longitude")),
        "height_m": _safe_float(row.get("Height")),
        "last_data": last_data.isoformat() if last_data else None,
        "data_age_days": data_age_days,
        "status": status,
        "flags": flags,
        "has_realtime": bool(realtime),
        "realtime_mountpoints": sorted(realtime.keys()),
        "receiver": receiver.get("Name") or "",
        "satellite_system": receiver.get("SatelliteSystem") or "",
        "antenna": antenna.get("Name") or "",
        "latest_product_date": product_date.isoformat() if product_date else None,
        "product_age_days": product_age_days,
    }


def _safe_float(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def build_payload(
    rows: dict[str, dict[str, Any]],
    source: dict[str, str],
    today: date | None = None,
) -> dict[str, Any]:
    today = today or datetime.now(UTC).date()
    last_dates = [parse_iso_date(row.get("LastData")) for row in rows.values()]
    valid_last_dates = [value for value in last_dates if value is not None]
    if not valid_last_dates:
        raise ValueError("No valid LastData values found in station metadata")

    network_latest = max(valid_last_dates)
    stations = [
        classify_station(station_id, row, network_latest)
        for station_id, row in sorted(rows.items())
    ]
    summary = {
        "total": len(stations),
        "healthy": sum(1 for station in stations if station["status"] == "healthy"),
        "stale": sum(1 for station in stations if station["status"] == "stale"),
        "missing": sum(1 for station in stations if station["status"] == "missing"),
        "anomaly": sum(1 for station in stations if station["status"] == "anomaly"),
        "with_realtime": sum(1 for station in stations if station["has_realtime"]),
        "flagged": sum(1 for station in stations if station["flags"]),
    }

    return {
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "project": {
            "name": "IGS Station Health Monitor",
            "description": "A static metadata/freshness dashboard built from public IGS station metadata.",
            "github_url": "https://github.com/lukehowlett97/igs-station-health-monitor",
            "live_demo_url": "https://igs-health.techlett.xyz",
            "proof_pack_url": "https://cv.techlett.xyz",
        },
        "source": source,
        "network_latest_data_date": network_latest.isoformat(),
        "source_age_days": (today - network_latest).days,
        "thresholds": {
            "stale_days": STALE_DAYS,
            "anomaly_days": ANOMALY_DAYS,
            "product_lag_days": PRODUCT_LAG_DAYS,
        },
        "summary": summary,
        "stations": stations,
    }


def write_payload(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--source-url", default=os.getenv("IGS_NETWORK_URL"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rows, source = load_source_rows(args.source, args.source_url)
    payload = build_payload(rows, source)
    write_payload(payload, args.output)
    print(
        f"Wrote {args.output} with {payload['summary']['total']} stations "
        f"(source={payload['source']['type']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
