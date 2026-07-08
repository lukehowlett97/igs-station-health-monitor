#!/usr/bin/env python3
"""Build the deployable static site into dist/."""

from __future__ import annotations

import shutil
from pathlib import Path

from build_health_data import DEFAULT_OUTPUT, build_payload, load_source_rows, parse_args, write_payload


ROOT = Path(__file__).resolve().parent
SITE_DIR = ROOT / "site"
DIST_DIR = ROOT / "dist"


def main() -> int:
    args = parse_args()
    rows, source = load_source_rows(args.source, args.source_url)
    payload = build_payload(rows, source)
    write_payload(payload, DEFAULT_OUTPUT)

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    shutil.copytree(SITE_DIR, DIST_DIR)

    print(f"Built {DIST_DIR} with {payload['summary']['total']} stations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
