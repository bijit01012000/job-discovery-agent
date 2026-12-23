#!/usr/bin/env python
"""Load seed files of already-verified boards into the `companies` table.

    python scripts/load_roster.py --dry-run seeds/companies.verified.yaml seeds/companies_mnc.yaml
    python scripts/load_roster.py seeds/companies.verified.yaml seeds/companies_mnc.yaml

scripts/verify_boards.py --write-db probes boards too, but understands only
four of the ATSes in ingest/adapters. This loads any of them, and fetches
nothing. Rows are matched on (ats, board_token), so repeating it adds no
duplicates, but it does switch every listed board back on.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from ingest.adapters import ADAPTERS          # noqa: E402
from verify_boards import upsert_companies    # noqa: E402  (also loads .env)


def rows_from(paths: list[str]) -> list[dict]:
    rows: dict[tuple[str, str], dict] = {}
    for path in paths:
        for e in yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []:
            if e["ats"] not in ADAPTERS:
                sys.exit(f"{path}: {e['name']}: no adapter for ats {e['ats']!r}")
            rows.setdefault((e["ats"], str(e["token"]).lower()), {
                "name": e["name"], "ats": e["ats"], "board_token": str(e["token"]),
                "category": e.get("category"), "priority": int(e.get("priority", 2)),
                "active": True, "consecutive_failures": 0})
    return list(rows.values())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("seeds", nargs="+")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    rows = rows_from(args.seeds)
    print(f"{len(rows)} boards: {dict(Counter(r['ats'] for r in rows))}")
    if not args.dry_run:
        upsert_companies(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
