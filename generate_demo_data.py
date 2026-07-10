#!/usr/bin/env python3
"""Generate a deterministic, public-safe IGS-style portfolio demo dataset."""

from __future__ import annotations

import json
import math
import random
import shutil
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "site" / "data"
SEED = 24071995
LATEST = date(2026, 7, 8)

# Weighted regional clusters keep the map recognisable as a global GNSS network.
CLUSTERS = [
    ("Europe", "FRA", 47, 9, 10, 22), ("North America", "USA", 39, -99, 13, 28),
    ("Asia-Pacific", "JPN", 36, 138, 8, 12), ("Oceania", "AUS", -28, 134, 12, 25),
    ("South America", "BRA", -18, -57, 15, 22), ("Africa", "ZAF", 3, 22, 20, 24),
    ("Polar", "ATA", -72, 20, 10, 75), ("Polar", "GRL", 72, -42, 8, 24),
    ("Asia-Pacific", "CHN", 33, 105, 12, 25), ("Asia-Pacific", "NZL", -42, 172, 5, 8),
]
PREFIXES = ["ABER", "ALGO", "AUCK", "BOGO", "CAPE", "CHUR", "DAVI", "EISA", "FALK", "GOLD", "HOB2", "IISC", "KIRU", "LPGS", "MADR", "NAIN", "ONSA", "PERT", "QUEE", "REYK", "SANT", "TIDB", "URUM", "VILL", "WIND", "YELL"]
ISSUES = [
    ("issue_low_signal_quality", "Signal degradation", "Investigate antenna environment"),
    ("issue_poor_satellite_coverage", "Coverage loss", "Check receiver/data pipeline"),
    ("issue_suspicious_tropo", "Atmospheric anomaly", "Monitor for recurrence"),
    ("issue_validation_fail", "Validation failure", "Check receiver/data pipeline"),
    ("issue_poor_geometry", "Multipath risk", "Inspect antenna surroundings"),
]


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    return round(max(low, min(high, value)), 1)


def write(name: str, payload: object) -> None:
    (OUT / name).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def band(score: float) -> str:
    return "critical" if score < 55 else "degraded" if score < 78 else "healthy"


def main() -> int:
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    history_dir = OUT / "station-history"
    if history_dir.exists():
        shutil.rmtree(history_dir)
    history_dir.mkdir()
    stations, all_history = [], defaultdict(list)
    for index in range(250):
        region, country, lat0, lon0, lat_spread, lon_spread = CLUSTERS[index % len(CLUSTERS)]
        station = f"{PREFIXES[index % len(PREFIXES)]}{index // len(PREFIXES):02d}{country}"
        latitude = round(max(-86, min(86, rng.gauss(lat0, lat_spread / 2))), 4)
        longitude = round(((rng.gauss(lon0, lon_spread / 2) + 180) % 360) - 180, 4)
        risk = rng.random()
        base = rng.uniform(88, 99) if risk < .79 else rng.uniform(61, 77) if risk < .95 else rng.uniform(35, 54)
        issue_key, issue_label, action = ISSUES[index % len(ISSUES)]
        component_bias = rng.uniform(-3.5, 3.5)
        for day_offset in range(13, -1, -1):
            day = LATEST - timedelta(days=day_offset)
            wave = 2.1 * math.sin((index * 1.7 + day_offset) / 3)
            incident = (risk > .95 and day_offset < 5) * rng.uniform(-6, -1)
            score = round(max(28, min(100, base + wave + incident + rng.uniform(-1.8, 1.8))), 1)
            status = band(score)
            availability = round(max(82, min(99.99, score + rng.uniform(0.5, 4))), 2)
            affected = status != "healthy"
            component = {
                "coverage_score": clamp(score + component_bias + rng.uniform(-4, 4)),
                "signal_score": clamp(score + component_bias + rng.uniform(-5, 4)),
                "atmosphere_score": clamp(score + rng.uniform(-4, 4)),
                "geometry_score": clamp(score + rng.uniform(-5, 3)),
                "validation_score": clamp(score + rng.uniform(-6, 3)),
            }
            if affected:
                dimension = {"issue_low_signal_quality": "signal_score", "issue_poor_satellite_coverage": "coverage_score", "issue_suspicious_tropo": "atmosphere_score", "issue_validation_fail": "validation_score", "issue_poor_geometry": "geometry_score"}[issue_key]
                component[dimension] = clamp(component[dimension] - rng.uniform(8, 19))
            item = {
                "station": station, "date": day.isoformat(), "ohi": score, "health_score": score, "health_band": status, "health_status": status,
                "availability_pct": availability, "health_change_1d": 0, "health_vs_7d_baseline": 0, "health_vs_30d_baseline": 0,
                **component,
                "n_epochs": int(max(180, 2880 * (availability / 100) + rng.uniform(-85, 45))),
                "n_satellites": rng.randint(24, 41) if not affected else rng.randint(12, 29),
                "mean_snr_dbhz": round(max(16, 30 + score / 5 + rng.uniform(-3, 3) - (8 if issue_key == "issue_low_signal_quality" and affected else 0)), 1),
                "mean_tropo_delay_m": round(max(0.7, 2.0 + rng.uniform(-0.45, 0.65) + (1.3 if issue_key == "issue_suspicious_tropo" and affected else 0)), 2),
                "pct_low_elevation": round(max(1, rng.uniform(3, 15) + (9 if issue_key == "issue_poor_geometry" and affected else 0)), 1),
                "pseudorange_null_fraction_pct": round(max(0, rng.uniform(0, 1.5) + (3 if issue_key == "issue_poor_satellite_coverage" and affected else 0)), 2),
                "lli_nonzero_count": int(max(0, rng.uniform(10, 180) + (850 if issue_key == "issue_low_signal_quality" and affected else 0))),
                "lli_nonzero_rate": round(rng.uniform(0, 0.08), 4),
                "primary_issue": issue_key if affected else None, "secondary_issues": ["issue_validation_fail"] if affected and issue_key != "issue_validation_fail" and rng.random() < .35 else [],
                "issue_flags": [issue_key, "recent_anomaly"] if affected else [], "issue_count": 2 if affected and rng.random() < .35 else (1 if affected else 0),
                "issue_type": "station_issue" if affected else None, "diagnosis_label": issue_label if affected else "Station stable",
                "diagnosis_explanation": f"{issue_label} detected in the latest observation window" if affected else "Station stable - no active anomaly",
                "diagnosis_headline": f"{issue_label} detected" if affected else "Station stable - no active anomaly",
                "recent_trend_labels": ["sustained_degradation"] if affected else [], "action_hint": action if affected else "No action required",
                "diagnosis_confidence": round(rng.uniform(.72, .94), 2) if affected else .9,
                "anomaly_flag": affected, "anomaly_type": "threshold" if affected else "none", "anomaly_severity": "high" if score < 55 else "medium" if affected else "none",
                "is_new_issue": affected and day_offset == 0 and rng.random() < .35, "is_ongoing_issue": affected and day_offset > 0, "is_resolved_issue": False,
                "completeness_change_1d": 0,
            }
            all_history[station].append(item)
        hist = all_history[station]
        latest = hist[-1]
        latest["health_change_1d"] = round(latest["health_score"] - hist[-2]["health_score"], 1)
        latest["health_vs_7d_baseline"] = round(latest["health_score"] - sum(x["health_score"] for x in hist[-8:-1]) / 7, 1)
        latest["health_vs_30d_baseline"] = round(latest["health_score"] - sum(x["health_score"] for x in hist[:-1]) / (len(hist) - 1), 1)
        latest["completeness_change_1d"] = latest["health_change_1d"]
        status = latest["health_band"]
        tags = latest["issue_flags"]
        headline = latest["diagnosis_headline"]
        station_record = {
            **latest, "station": station, "id": station, "name": f"{region} reference station {index + 1:03d}", "region": region,
            "latitude": latitude, "longitude": longitude, "status": status,
            "recent_anomaly": headline if tags else "No active anomaly in the last 24 hours",
            "timeline": [{"health_score": item["health_score"], "health_band": item["health_band"]} for item in hist],
            "constellations": {name: {"availability_pct": round(max(75, min(100, latest["availability_pct"] + rng.uniform(-5, 2))), 1), "satellites": rng.randint(5, 12)} for name in ("GPS", "Galileo", "GLONASS", "BeiDou")},
        }
        stations.append(station_record)
        write(f"station-history/{station}.json", {"generated_at": "2026-07-08T12:00:00Z", "station": station, "history": hist})

    station_by_id = {station["station"]: station for station in stations}
    for day_index in range(14):
        day_rows = sorted((values[day_index] for values in all_history.values()), key=lambda item: item["health_score"], reverse=True)
        mean = statistics.mean(item["health_score"] for item in day_rows)
        deviation = statistics.pstdev(item["health_score"] for item in day_rows) or 1
        for rank, item in enumerate(day_rows, 1):
            item["health_rank_global"] = rank
            item["health_percentile_global"] = round(100 * (len(day_rows) - rank) / max(1, len(day_rows) - 1), 1)
            item["health_zscore_global"] = round((item["health_score"] - mean) / deviation, 2)
            item["network_station_count"] = len(day_rows)
    for station_id, rows in all_history.items():
        station_by_id[station_id].update({key: rows[-1][key] for key in ("health_rank_global", "health_percentile_global", "health_zscore_global", "network_station_count")})
        write(f"station-history/{station_id}.json", {"generated_at": "2026-07-08T12:00:00Z", "station": station_id, "history": rows})

    counts = Counter(s["health_band"] for s in stations)
    avg = round(sum(s["health_score"] for s in stations) / len(stations), 1)
    constellations = {name: {"availability_pct": round(sum(s["constellations"][name]["availability_pct"] for s in stations) / len(stations), 1), "satellites": sum(s["constellations"][name]["satellites"] for s in stations)} for name in ("GPS", "Galileo", "GLONASS", "BeiDou")}
    regions = []
    for region in sorted({s["region"] for s in stations}):
        group = [s for s in stations if s["region"] == region]
        regions.append({"region": region, "stations": len(group), "health": round(sum(s["health_score"] for s in group)/len(group), 1), "degraded": sum(s["health_band"] == "degraded" for s in group), "critical": sum(s["health_band"] == "critical" for s in group)})
    worst = sorted(stations, key=lambda s: s["health_score"])
    movers = sorted(stations, key=lambda s: abs(s["health_change_1d"]), reverse=True)
    history = []
    for i in range(14):
        rows = [values[i] for values in all_history.values()]
        issue_count = lambda key: sum(key in row["issue_flags"] for row in rows)
        ordered = sorted(rows, key=lambda row: row["health_score"])
        history.append({
            "date": rows[0]["date"], "station_count": len(rows),
            "avg_health_score": round(statistics.mean(row["health_score"] for row in rows), 1),
            "median_health_score": round(statistics.median(row["health_score"] for row in rows), 1),
            "degraded_count": sum(row["health_band"] == "degraded" for row in rows), "critical_count": sum(row["health_band"] == "critical" for row in rows),
            "signal_issue_count": issue_count("issue_low_signal_quality"), "coverage_issue_count": issue_count("issue_poor_satellite_coverage"),
            "tropo_issue_count": issue_count("issue_suspicious_tropo"), "validation_issue_count": issue_count("issue_validation_fail"), "geometry_issue_count": issue_count("issue_poor_geometry"),
            "worst_station": ordered[0]["station"], "worst_health_score": ordered[0]["health_score"],
            "best_station": ordered[-1]["station"], "best_health_score": ordered[-1]["health_score"],
            "avg_signal_score": round(statistics.mean(row["signal_score"] for row in rows), 1), "avg_coverage_score": round(statistics.mean(row["coverage_score"] for row in rows), 1),
            "avg_atmosphere_score": round(statistics.mean(row["atmosphere_score"] for row in rows), 1), "avg_geometry_score": round(statistics.mean(row["geometry_score"] for row in rows), 1),
            "anomaly_count": sum(row["anomaly_flag"] for row in rows), "new_issue_count": sum(row["is_new_issue"] for row in rows), "resolved_issue_count": sum(row["is_resolved_issue"] for row in rows),
        })
    issue_modes = {"issue_low_signal_quality": "signal", "issue_poor_satellite_coverage": "coverage", "issue_suspicious_tropo": "tropo", "issue_validation_fail": "validation", "issue_poor_geometry": "geometry"}
    summaries = []
    for station in stations:
        rows = all_history[station["station"]]
        scores = [row["health_score"] for row in rows]
        flags = [row["primary_issue"] for row in rows if row["primary_issue"]]
        mode = Counter(flags).most_common(1)[0][0] if flags else None
        summaries.append({
            "station": station["station"], "name": station["name"], "region": station["region"], "days_observed": len(rows), "latest_date": rows[-1]["date"],
            "latest_health_score": rows[-1]["health_score"], "mean_health_score": round(statistics.mean(scores), 1), "median_health_score": round(statistics.median(scores), 1),
            "min_health_score": min(scores), "max_health_score": max(scores), "stability_score": round(max(0, 100 - statistics.pstdev(scores) * 8), 1),
            "degraded_day_count": sum(row["health_band"] == "degraded" for row in rows), "critical_day_count": sum(row["health_band"] == "critical" for row in rows),
            "signal_issue_count": sum(row["primary_issue"] == "issue_low_signal_quality" for row in rows), "coverage_issue_count": sum(row["primary_issue"] == "issue_poor_satellite_coverage" for row in rows),
            "validation_issue_count": sum(row["primary_issue"] == "issue_validation_fail" for row in rows), "tropo_issue_count": sum(row["primary_issue"] == "issue_suspicious_tropo" for row in rows), "geometry_issue_count": sum(row["primary_issue"] == "issue_poor_geometry" for row in rows),
            "latest_global_rank": rows[-1]["health_rank_global"], "mean_global_rank": round(statistics.mean(row["health_rank_global"] for row in rows), 1), "health_percentile": rows[-1]["health_percentile_global"],
            "primary_issue_mode": issue_modes.get(mode) if mode else None, "latest_health_change_1d": rows[-1]["health_change_1d"], "latest_health_vs_7d_baseline": rows[-1]["health_vs_7d_baseline"],
            "latest_health_status": rows[-1]["health_status"], "latest_anomaly_flag": rows[-1]["anomaly_flag"], "latest_anomaly_severity": rows[-1]["anomaly_severity"],
        })
    payload = {"generated_at": "2026-07-08T12:00:00Z", "mode": "observation_metrics", "source": {"type": "deterministic_synthetic_demo", "value": "fixed-seed IGS-style portfolio network"}, "summary": {"total": 250, "healthy": counts["healthy"], "degraded": counts["degraded"], "critical": counts["critical"], "average_ohi": avg, "availability_pct": round(sum(s["availability_pct"] for s in stations)/250, 2), "alerts_24h": counts["degraded"] + counts["critical"] + 7, "latest_date": LATEST.isoformat(), "worst_station": worst[0], "newest_anomaly": worst[0]}, "stations": stations, "regional_summary": regions, "constellation_health": constellations, "incidents": [{"station": s["station"], "severity": s["health_band"], "message": s["recent_anomaly"], "time": "last 24h"} for s in worst[:7]], "insights": ["Europe health improving by +1.2% over 7 days", f"{counts['degraded']} stations currently require attention", "Galileo availability reduced across Asia-Pacific", f"{worst[0]['station']} recommended for inspection"]}
    write("stations-latest.json", payload)
    write("network-history.json", {"generated_at": payload["generated_at"], "history": history})
    write("network-movers.json", {"generated_at": payload["generated_at"], "movers": movers[:14]})
    write("stations-summary.json", {"generated_at": payload["generated_at"], "stations": summaries})
    satellites = []
    for prefix, constellation, altitude in (("G", "GPS", 20180), ("E", "Galileo", 23222), ("R", "GLONASS", 19100), ("C", "BeiDou", 21528)):
        for prn in range(1, 17):
            latitude = round(62 * math.sin((prn * 23 + len(satellites) * 11) * math.pi / 180), 1)
            longitude = round(((prn * 37 + len(satellites) * 13) % 360) - 180, 1)
            satellites.append({"sv_id": f"{prefix}{prn:02d}", "prn": prn, "constellation": constellation, "latitude": latitude, "longitude": longitude, "altitude_km": altitude, "x_km": 0, "y_km": 0, "z_km": 0, "clock_us": 0, "epoch": "2026-07-08T12:00:00Z"})
    write("satellites-latest.json", satellites)
    print("Wrote deterministic portfolio demo data for 250 stations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
