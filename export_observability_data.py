#!/usr/bin/env python3
"""Export sanitized observation-derived metrics for the static dashboard.

This script reads already-generated rnx_tool/GNSS Observatory summary artifacts
and writes public-safe JSON files under site/data. It does not publish raw RINEX,
local file paths, credentials, or private source datasets.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = ROOT / "site" / "data"
DEFAULT_METADATA_PATH = DEFAULT_OUTPUT_DIR / "station-health.json"

STATIC_STATION_REGISTRY: dict[str, dict[str, Any]] = {
    "TLSE00FRA": {"region": "Europe", "longitude": 1.4807, "latitude": 43.5597},
    "BRUX00BEL": {"region": "Europe", "longitude": 4.3583, "latitude": 50.7981},
    "JFNG00CHN": {"region": "Asia", "longitude": 114.4910, "latitude": 30.5160},
    "KITG00UZB": {"region": "Asia", "longitude": 66.8853, "latitude": 39.1347},
    "KOKV00USA": {"region": "North America", "longitude": -159.6650, "latitude": 22.1263},
    "MATE00ITA": {"region": "Europe", "longitude": 16.7046, "latitude": 40.6490},
    "NIST00USA": {"region": "North America", "longitude": -105.2620, "latitude": 40.1354},
    "ONSA00SWE": {"region": "Europe", "longitude": 11.9255, "latitude": 57.3953},
    "PERT00AUS": {"region": "Oceania", "longitude": 115.8847, "latitude": -31.8020},
    "PTBB00DEU": {"region": "Europe", "longitude": 10.4594, "latitude": 52.2963},
}


def discover_metrics_dir() -> Path | None:
    configured = os.getenv("OBSERVABILITY_METRICS_DIR") or os.getenv("GNSS_METRICS_DIR")
    candidates = []
    if configured:
        candidates.append(Path(configured))
    candidates.extend(
        [
            ROOT.parent / "custom-scripts" / "gnss" / "rnx_tool" / "data" / "metrics",
            ROOT.parent / "gnss" / "rnx_tool" / "data" / "metrics",
            Path.home() / "code" / "projects" / "custom-scripts" / "gnss" / "rnx_tool" / "data" / "metrics",
        ]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float):
        return math.isnan(value)
    text = str(value).strip()
    return text == "" or text.lower() in {"nan", "none", "null", "<na>"}


def _text(value: Any) -> str | None:
    return None if _is_missing(value) else str(value).strip()


def _float(value: Any) -> float | None:
    if _is_missing(value):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(parsed) else round(parsed, 4)


def _int(value: Any) -> int | None:
    parsed = _float(value)
    return None if parsed is None else int(round(parsed))


def _bool(value: Any) -> bool:
    if _is_missing(value):
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _split_list(value: Any) -> list[str]:
    if _is_missing(value):
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return [part.strip().strip("'\"") for part in text.split(",") if part.strip().strip("'\"")]


def _read_table(metrics_dir: Path, stem: str) -> list[dict[str, Any]]:
    parquet_path = metrics_dir / f"{stem}.parquet"
    csv_path = metrics_dir / f"{stem}.csv"
    if parquet_path.exists():
        try:
            import pandas as pd
        except ImportError:
            if not csv_path.exists():
                return []
        else:
            frame = pd.read_parquet(parquet_path)
            return frame.where(pd.notna(frame), None).to_dict(orient="records")

    if csv_path.exists():
        with csv_path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    return []


def _load_metadata(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    stations = payload.get("stations", [])
    return {str(item.get("station_id")): item for item in stations if item.get("station_id")}


def _health_band(score: int | None, issue_flags: list[str]) -> str:
    if score is None or score < 40:
        return "critical"
    if score < 70 or issue_flags:
        return "degraded"
    return "healthy"


ISSUE_LABELS = {
    "low_signal_quality": "signal degradation",
    "high_missing_pseudorange": "data quality instability",
    "poor_satellite_coverage": "coverage degradation",
    "low_epoch_coverage": "coverage loss",
    "suspicious_tropo": "atmospheric anomaly",
    "poor_geometry": "geometry weakness",
    "validation_fail": "validation failure",
    "validation": "validation issue",
    "coverage": "coverage degradation",
    "signal": "signal degradation",
    "tropo": "atmospheric anomaly",
    "geometry": "geometry weakness",
    "missing": "data quality instability",
    "satellite": "coverage degradation",
}


def build_recent_trend_labels(row: dict[str, Any]) -> list[str]:
    labels: list[str] = []
    change_1d = _float(row.get("health_change_1d"))
    baseline_7d = _float(row.get("health_vs_7d_baseline") or row.get("health_delta_vs_7d_baseline"))
    percentile = _float(row.get("health_percentile_global"))
    zscore = _float(row.get("health_zscore_global"))
    if _bool(row.get("is_resolved_issue")) or (_text(row.get("health_band")) == "healthy" and change_1d is not None and change_1d >= 4):
        labels.append("recovery")
    if change_1d is not None and abs(change_1d) >= 8:
        labels.append("abrupt_change")
    if baseline_7d is not None and baseline_7d <= -4:
        labels.append("sustained_degradation")
    if (percentile is not None and percentile < 35) or (zscore is not None and zscore <= -1.5):
        labels.append("chronic_underperformance")
    return labels


def _issue_label(row: dict[str, Any]) -> str:
    primary = (_text(row.get("primary_issue")) or "").removeprefix("issue_")
    if primary in ISSUE_LABELS:
        return ISSUE_LABELS[primary]
    issue_type = _text(row.get("issue_type")) or ""
    return ISSUE_LABELS.get(issue_type, "station anomaly")


def build_diagnosis_headline(row: dict[str, Any], issue_flags: list[str], band: str) -> str:
    trends = set(build_recent_trend_labels(row))
    issue = _issue_label(row)
    if _bool(row.get("is_resolved_issue")):
        return f"Recovered from {issue}"
    if band == "healthy" and not _bool(row.get("anomaly_flag")) and not issue_flags:
        return "Station stable - no active anomaly"
    if _bool(row.get("is_ongoing_issue")) and "sustained_degradation" in trends:
        return f"Ongoing {issue} detected"
    if _bool(row.get("is_ongoing_issue")):
        return f"Ongoing {issue} likely"
    if _bool(row.get("is_new_issue")):
        return f"Recent {issue} detected"
    if "recovery" in trends:
        return f"Recovering from {issue}"
    if _bool(row.get("anomaly_flag")):
        return f"Recent {issue} suspected"
    return _text(row.get("diagnosis_label")) or "Recent station anomaly suspected"


def build_action_hint(row: dict[str, Any], band: str) -> str:
    issue = (_text(row.get("primary_issue")) or "").removeprefix("issue_")
    severity = _text(row.get("anomaly_severity")) or ""
    if _bool(row.get("is_resolved_issue")):
        return "Monitor for recurrence"
    if band == "healthy" and not _bool(row.get("anomaly_flag")):
        return "No action required"
    if issue in {"validation_fail", "validation", "high_missing_pseudorange", "missing", "low_epoch_coverage", "coverage", "satellite"}:
        return "Check receiver/data pipeline"
    if issue in {"low_signal_quality", "signal", "poor_geometry", "geometry"}:
        return "Investigate antenna environment"
    if issue in {"suspicious_tropo", "tropo"}:
        return "Monitor for recurrence" if severity in {"low", "medium"} else "Monitor closely"
    return "Monitor for recurrence"


def _station_record(row: dict[str, Any], metadata: dict[str, dict[str, Any]]) -> dict[str, Any]:
    station = str(row.get("station") or "")
    meta = {**STATIC_STATION_REGISTRY.get(station, {}), **metadata.get(station, {})}
    issue_flags = _split_list(row.get("issue_flags") or row.get("issue_labels"))
    score = _int(row.get("health_score") or row.get("ohi"))
    band = _text(row.get("health_status")) or _health_band(score, issue_flags)
    return {
        "station": station,
        "name": meta.get("station_id") or station,
        "region": meta.get("country_or_region") or _text(row.get("region")),
        "date": _text(row.get("date")),
        "latitude": meta.get("latitude"),
        "longitude": meta.get("longitude"),
        "ohi": _int(row.get("ohi")) or score,
        "health_score": score,
        "health_band": _health_band(score, issue_flags),
        "health_status": band,
        "validation_status": _text(row.get("validation_status")),
        "diagnosis_label": _text(row.get("diagnosis_label")),
        "diagnosis_headline": build_diagnosis_headline(row, issue_flags, band),
        "action_hint": build_action_hint(row, band),
        "recent_trend_labels": build_recent_trend_labels(row),
        "issue_flags": issue_flags,
        "primary_issue": _text(row.get("primary_issue")),
        "issue_type": _text(row.get("issue_type")),
        "issue_count": _int(row.get("issue_count")) or len(issue_flags),
        "coverage_score": _int(row.get("coverage_score")),
        "signal_score": _int(row.get("signal_score")),
        "atmosphere_score": _int(row.get("atmosphere_score")),
        "geometry_score": _int(row.get("geometry_score")),
        "validation_score": _int(row.get("validation_score")),
        "n_epochs": _int(row.get("n_epochs")),
        "n_satellites": _int(row.get("n_satellites")),
        "mean_snr_dbhz": _float(row.get("mean_snr_dBHz") or row.get("mean_snr_dbhz")),
        "mean_tropo_delay_m": _float(row.get("mean_tropo_delay_m")),
        "pct_low_elevation": _float(row.get("pct_low_elevation")),
        "pseudorange_null_fraction_pct": _float(row.get("null_fraction_C_obs") or row.get("pseudorange_null_fraction_pct")),
        "lli_nonzero_count": _int(row.get("lli_nonzero_count")),
        "lli_nonzero_rate": _float(row.get("lli_nonzero_rate")),
        "health_change_1d": _float(row.get("health_change_1d")),
        "health_vs_7d_baseline": _float(row.get("health_vs_7d_baseline")),
        "health_vs_30d_baseline": _float(row.get("health_vs_30d_baseline")),
        "health_rank_global": _int(row.get("health_rank_global")),
        "health_percentile_global": _float(row.get("health_percentile_global")),
        "health_zscore_global": _float(row.get("health_zscore_global")),
        "network_station_count": _int(row.get("network_station_count")),
        "anomaly_flag": _bool(row.get("anomaly_flag")),
        "anomaly_type": _text(row.get("anomaly_type")) or "none",
        "anomaly_severity": _text(row.get("anomaly_severity")) or "none",
        "is_new_issue": _bool(row.get("is_new_issue")),
        "is_ongoing_issue": _bool(row.get("is_ongoing_issue")),
        "is_resolved_issue": _bool(row.get("is_resolved_issue")),
    }


def _summary_record(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "station": _text(row.get("station")),
        "days_observed": _int(row.get("days_observed")) or 0,
        "latest_date": _text(row.get("latest_date")),
        "latest_health_score": _int(row.get("latest_health_score")),
        "mean_health_score": _float(row.get("mean_health_score")),
        "stability_score": _float(row.get("stability_score")),
        "degraded_day_count": _int(row.get("degraded_day_count")) or 0,
        "critical_day_count": _int(row.get("critical_day_count")) or 0,
        "signal_issue_count": _int(row.get("signal_issue_count")) or 0,
        "coverage_issue_count": _int(row.get("coverage_issue_count")) or 0,
        "validation_issue_count": _int(row.get("validation_issue_count")) or 0,
        "tropo_issue_count": _int(row.get("tropo_issue_count")) or 0,
        "geometry_issue_count": _int(row.get("geometry_issue_count")) or 0,
        "primary_issue_mode": _text(row.get("primary_issue_mode")),
    }


def _network_record(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "date": _text(row.get("date")),
        "station_count": _int(row.get("station_count")) or 0,
        "avg_health_score": _float(row.get("avg_health_score")),
        "median_health_score": _float(row.get("median_health_score")),
        "degraded_count": _int(row.get("degraded_count")) or 0,
        "critical_count": _int(row.get("critical_count")) or 0,
        "signal_issue_count": _int(row.get("signal_issue_count")) or 0,
        "coverage_issue_count": _int(row.get("coverage_issue_count")) or 0,
        "tropo_issue_count": _int(row.get("tropo_issue_count")) or 0,
        "validation_issue_count": _int(row.get("validation_issue_count")) or 0,
        "geometry_issue_count": _int(row.get("geometry_issue_count")) or 0,
        "worst_station": _text(row.get("worst_station")),
        "worst_health_score": _int(row.get("worst_health_score")),
        "best_station": _text(row.get("best_station")),
        "best_health_score": _int(row.get("best_health_score")),
        "anomaly_count": _int(row.get("anomaly_count")) or 0,
        "new_issue_count": _int(row.get("new_issue_count")) or 0,
        "resolved_issue_count": _int(row.get("resolved_issue_count")) or 0,
    }


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def export_observability(metrics_dir: Path, output_dir: Path, metadata_path: Path) -> dict[str, Any]:
    station_rows = _read_table(metrics_dir, "station_day_summary")
    if not station_rows:
        return {"mode": "metadata_only", "reason": "station_day_summary artifact not found"}

    metadata = _load_metadata(metadata_path)
    generated_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    latest_rows: dict[str, dict[str, Any]] = {}
    for row in station_rows:
        station = _text(row.get("station"))
        date = _text(row.get("date"))
        if not station or not date:
            continue
        if station not in latest_rows or date > str(latest_rows[station].get("date", "")):
            latest_rows[station] = row

    latest = [_station_record(row, metadata) for row in latest_rows.values()]
    latest.sort(key=lambda item: (item.get("health_score") is None, item.get("health_score") or 999, item.get("station") or ""))

    summary_counts = Counter(item["health_band"] for item in latest)
    anomalies = [item for item in latest if item.get("anomaly_flag")]
    newest_anomaly = sorted(anomalies, key=lambda item: item.get("date") or "", reverse=True)[:1]
    worst_station = latest[0] if latest else None

    latest_payload = {
        "generated_at": generated_at,
        "mode": "observation_metrics",
        "source": {"type": "generated_metrics", "value": "sanitized rnx_tool/GNSS Observatory summary artifacts"},
        "summary": {
            "total": len(latest),
            "healthy": summary_counts.get("healthy", 0),
            "degraded": summary_counts.get("degraded", 0),
            "critical": summary_counts.get("critical", 0),
            "average_ohi": round(sum(item.get("ohi") or 0 for item in latest) / len(latest), 1) if latest else None,
            "anomaly_count": len(anomalies),
            "latest_date": max((item.get("date") or "" for item in latest), default=None),
            "worst_station": worst_station,
            "newest_anomaly": newest_anomaly[0] if newest_anomaly else None,
        },
        "stations": latest,
    }
    _write_json(output_dir / "stations-latest.json", latest_payload)

    station_summary = [_summary_record(row) for row in _read_table(metrics_dir, "station_summary")]
    station_summary = [item for item in station_summary if item.get("station")]
    station_summary.sort(key=lambda item: item.get("latest_health_score") or -1, reverse=True)
    _write_json(output_dir / "stations-summary.json", {"generated_at": generated_at, "stations": station_summary})

    network_history = [_network_record(row) for row in _read_table(metrics_dir, "network_day_summary")]
    network_history = [item for item in network_history if item.get("date")]
    network_history.sort(key=lambda item: item.get("date") or "")
    _write_json(output_dir / "network-history.json", {"generated_at": generated_at, "history": network_history})

    movers = [item for item in latest if item.get("health_change_1d") is not None]
    movers.sort(key=lambda item: abs(item.get("health_change_1d") or 0), reverse=True)
    _write_json(output_dir / "network-movers.json", {"generated_at": generated_at, "movers": movers[:12]})

    history_dir = output_dir / "station-history"
    if history_dir.exists():
        shutil.rmtree(history_dir)
    by_station: dict[str, list[dict[str, Any]]] = {}
    for row in station_rows:
        station = _text(row.get("station"))
        if station:
            by_station.setdefault(station, []).append(_station_record(row, metadata))
    for station, rows in by_station.items():
        rows.sort(key=lambda item: item.get("date") or "")
        _write_json(history_dir / f"{station}.json", {"generated_at": generated_at, "station": station, "history": rows})

    return {
        "mode": "observation_metrics",
        "stations": len(latest),
        "history_files": len(by_station),
        "metrics_dir": str(metrics_dir),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA_PATH)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    metrics_dir = args.metrics_dir or discover_metrics_dir()
    if metrics_dir is None:
        print("No observability metrics directory found; keeping metadata-only dashboard")
        return 0
    result = export_observability(metrics_dir, args.output_dir, args.metadata)
    if result["mode"] != "observation_metrics":
        print(f"No observation metrics exported: {result['reason']}")
        return 0
    print(
        f"Wrote static observability JSON for {result['stations']} stations "
        f"from {result['metrics_dir']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
