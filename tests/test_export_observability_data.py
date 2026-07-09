from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from export_observability_data import export_observability


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


class ExportObservabilityDataTests(unittest.TestCase):
    def test_exports_static_observability_json_from_csv_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            metrics_dir = root / "metrics"
            output_dir = root / "site" / "data"
            metadata_path = output_dir / "station-health.json"
            metadata_path.parent.mkdir(parents=True)
            metadata_path.write_text(
                json.dumps(
                    {
                        "stations": [
                            {
                                "station_id": "BRUX00BEL",
                                "country_or_region": "BEL",
                                "latitude": 50.8,
                                "longitude": 4.3,
                            },
                            {
                                "station_id": "MATE00ITA",
                                "country_or_region": "ITA",
                                "latitude": 40.6,
                                "longitude": 16.7,
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )

            station_rows = [
                {
                    "station": "BRUX00BEL",
                    "date": "2026-04-15",
                    "health_score": "91",
                    "ohi": "91",
                    "health_status": "healthy",
                    "validation_status": "pass",
                    "issue_flags": "",
                    "issue_count": "0",
                    "coverage_score": "94",
                    "signal_score": "88",
                    "atmosphere_score": "92",
                    "geometry_score": "86",
                    "validation_score": "100",
                    "n_epochs": "2880",
                    "n_satellites": "32",
                    "mean_snr_dBHz": "42.1",
                    "mean_tropo_delay_m": "2.4",
                    "pct_low_elevation": "0.12",
                    "null_fraction_C_obs": "0.01",
                    "lli_nonzero_count": "8",
                    "lli_nonzero_rate": "0.001",
                    "health_change_1d": "2",
                    "health_vs_7d_baseline": "1",
                    "health_percentile_global": "90",
                    "health_zscore_global": "1.1",
                    "primary_issue": "",
                    "issue_type": "none",
                    "anomaly_flag": "false",
                    "anomaly_severity": "none",
                    "is_new_issue": "false",
                    "is_ongoing_issue": "false",
                    "is_resolved_issue": "false",
                    "diagnosis_label": "healthy",
                },
                {
                    "station": "MATE00ITA",
                    "date": "2026-04-15",
                    "health_score": "35",
                    "ohi": "35",
                    "health_status": "critical",
                    "validation_status": "fail",
                    "issue_flags": "validation,signal",
                    "issue_count": "2",
                    "coverage_score": "55",
                    "signal_score": "30",
                    "atmosphere_score": "70",
                    "geometry_score": "80",
                    "validation_score": "0",
                    "n_epochs": "1800",
                    "n_satellites": "17",
                    "mean_snr_dBHz": "28.2",
                    "mean_tropo_delay_m": "2.8",
                    "pct_low_elevation": "0.2",
                    "null_fraction_C_obs": "0.22",
                    "lli_nonzero_count": "650",
                    "lli_nonzero_rate": "0.03",
                    "health_change_1d": "-24",
                    "health_vs_7d_baseline": "-12",
                    "health_percentile_global": "8",
                    "health_zscore_global": "-2.4",
                    "primary_issue": "validation",
                    "issue_type": "validation",
                    "anomaly_flag": "true",
                    "anomaly_severity": "high",
                    "is_new_issue": "true",
                    "is_ongoing_issue": "false",
                    "is_resolved_issue": "false",
                    "diagnosis_label": "validation failed",
                },
            ]
            write_csv(metrics_dir / "station_day_summary.csv", station_rows)
            write_csv(
                metrics_dir / "station_summary.csv",
                [
                    {
                        "station": "BRUX00BEL",
                        "days_observed": "1",
                        "latest_date": "2026-04-15",
                        "latest_health_score": "91",
                        "mean_health_score": "91",
                        "stability_score": "100",
                        "degraded_day_count": "0",
                        "critical_day_count": "0",
                        "signal_issue_count": "0",
                        "coverage_issue_count": "0",
                        "validation_issue_count": "0",
                        "tropo_issue_count": "0",
                        "geometry_issue_count": "0",
                        "primary_issue_mode": "none",
                    }
                ],
            )
            write_csv(
                metrics_dir / "network_day_summary.csv",
                [
                    {
                        "date": "2026-04-15",
                        "station_count": "2",
                        "avg_health_score": "63",
                        "median_health_score": "63",
                        "degraded_count": "0",
                        "critical_count": "1",
                        "signal_issue_count": "1",
                        "coverage_issue_count": "0",
                        "tropo_issue_count": "0",
                        "validation_issue_count": "1",
                        "geometry_issue_count": "0",
                        "worst_station": "MATE00ITA",
                        "worst_health_score": "35",
                        "best_station": "BRUX00BEL",
                        "best_health_score": "91",
                        "anomaly_count": "1",
                        "new_issue_count": "1",
                        "resolved_issue_count": "0",
                    }
                ],
            )

            result = export_observability(metrics_dir, output_dir, metadata_path)

            latest = json.loads((output_dir / "stations-latest.json").read_text(encoding="utf-8"))
            movers = json.loads((output_dir / "network-movers.json").read_text(encoding="utf-8"))
            history = json.loads((output_dir / "station-history" / "MATE00ITA.json").read_text(encoding="utf-8"))

        self.assertEqual(result["mode"], "observation_metrics")
        self.assertEqual(latest["summary"]["total"], 2)
        self.assertEqual(latest["summary"]["critical"], 1)
        self.assertEqual(latest["summary"]["worst_station"]["station"], "MATE00ITA")
        self.assertEqual(latest["summary"]["newest_anomaly"]["station"], "MATE00ITA")
        self.assertEqual(movers["movers"][0]["station"], "MATE00ITA")
        self.assertEqual(history["history"][0]["diagnosis_headline"], "Recent validation issue detected")

    def test_missing_station_day_summary_keeps_metadata_only_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = export_observability(
                Path(temp_dir) / "metrics",
                Path(temp_dir) / "site" / "data",
                Path(temp_dir) / "site" / "data" / "station-health.json",
            )

        self.assertEqual(result["mode"], "metadata_only")


if __name__ == "__main__":
    unittest.main()
