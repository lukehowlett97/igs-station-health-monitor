from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from build_health_data import (
    build_payload,
    load_source_rows,
    write_payload,
)


class BuildHealthDataTests(unittest.TestCase):
    def test_build_payload_classifies_statuses_and_summary(self) -> None:
        rows = {
            "HEAL00USA": {
                "CountryOrRegion": "USA",
                "Latitude": "40.0",
                "Longitude": "-75.0",
                "Receiver": {"Name": "SEPT POLARX5", "SatelliteSystem": "GPS+GLO+GAL"},
                "Antenna": {"Name": "TRM59800.99"},
                "LastData": "2026-04-16",
                "RealTime": {"HEAL00USA0": {"GPS": "1077"}},
                "Product": {"Ultra": {"jgx": "2026-04-16"}},
            },
            "STAL00BEL": {
                "CountryOrRegion": "BEL",
                "Latitude": "50.0",
                "Longitude": "4.0",
                "Receiver": {"Name": "LEICA GR30", "SatelliteSystem": "GPS+GAL"},
                "Antenna": {"Name": "LEIAR20"},
                "LastData": "2026-04-10",
                "RealTime": {},
                "Product": {"Rapid": {"jgx": "2026-04-08"}},
            },
            "MISS00ITA": {
                "CountryOrRegion": "ITA",
                "Latitude": "41.0",
                "Longitude": "12.0",
                "Receiver": {"Name": "TRIMBLE ALLOY"},
                "Antenna": {"Name": "TRM59800.00"},
                "LastData": "",
                "RealTime": {},
                "Product": {},
            },
            "ANOM00GBR": {
                "CountryOrRegion": "GBR",
                "Latitude": "",
                "Longitude": "-1.0",
                "Receiver": {},
                "Antenna": {},
                "LastData": "2026-03-20",
                "RealTime": {},
                "Product": {"Final": {"cod": "2026-03-20"}},
            },
        }

        payload = build_payload(rows, {"type": "test", "value": "inline"}, today=date(2026, 4, 20))
        by_station = {station["station_id"]: station for station in payload["stations"]}

        self.assertEqual(payload["network_latest_data_date"], "2026-04-16")
        self.assertEqual(payload["source_age_days"], 4)
        self.assertEqual(payload["summary"]["healthy"], 1)
        self.assertEqual(payload["summary"]["stale"], 1)
        self.assertEqual(payload["summary"]["missing"], 1)
        self.assertEqual(payload["summary"]["anomaly"], 1)
        self.assertEqual(by_station["HEAL00USA"]["status"], "healthy")
        self.assertEqual(by_station["STAL00BEL"]["status"], "stale")
        self.assertIn("stale_last_data", by_station["STAL00BEL"]["flags"])
        self.assertIn("no_realtime_stream", by_station["STAL00BEL"]["flags"])
        self.assertEqual(by_station["MISS00ITA"]["status"], "missing")
        self.assertIn("missing_last_data", by_station["MISS00ITA"]["flags"])
        self.assertEqual(by_station["ANOM00GBR"]["status"], "anomaly")
        self.assertIn("missing_coordinates", by_station["ANOM00GBR"]["flags"])

    def test_missing_primary_source_falls_back_to_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            rows, source = load_source_rows(Path(temp_dir) / "missing.json")

        self.assertEqual(source["type"], "fallback_fixture")
        self.assertIn("BRUX00BEL", rows)

    def test_write_payload_creates_json_output(self) -> None:
        payload = {
            "project": {"name": "IGS Station Health Monitor"},
            "summary": {"total": 0},
            "stations": [],
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "site" / "data" / "station-health.json"
            write_payload(payload, output)
            written = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(written["project"]["name"], "IGS Station Health Monitor")


if __name__ == "__main__":
    unittest.main()
