#!/usr/bin/env python
"""Apply db/migrations/*.sql in numeric order, stopping at the first failure.

    python scripts/apply_migrations.py --check      # connect and report; changes nothing
    python scripts/apply_migrations.py              # all of them, on an empty database
    python scripts/apply_migrations.py --from 32    # only new ones, later

Each file runs in its own transaction, so a failing file leaves nothing behind.
Needs psycopg2 plus SUPABASE_URL and SUPABASE_DB_PASSWORD in .env. Connects
through the session pooler, because the direct host is IPv6-only.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from dotenv import load_dotenv   # noqa: E402

load_dotenv(ROOT / ".env")
import psycopg2                  # noqa: E402

from backup import source_params   # noqa: E402

# Supabase puts projects on either pooler cluster and does not say which.
POOLERS = ("aws-0-ap-south-1.pooler.supabase.com", "aws-1-ap-south-1.pooler.supabase.com")


def connect():
    params = source_params()
    hosts = [os.environ["SUPABASE_POOLER_HOST"]] if os.environ.get("SUPABASE_POOLER_HOST") else POOLERS
    errors = []
    for host in hosts:
        try:
            conn = psycopg2.connect(connect_timeout=20, sslmode="require", **{**params, "host": host})
            print(f"connected through {host}")
            return conn
        except psycopg2.OperationalError as exc:
            errors.append(f"  {host}: {str(exc).strip().splitlines()[-1]}")
    sys.exit("could not connect:\n" + "\n".join(errors))


def tables(conn) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("select tablename from pg_tables where schemaname = 'public' order by 1")
        return [r[0] for r in cur.fetchall()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--from", dest="start", type=int, default=1)
    args = ap.parse_args()
    conn = connect()
    existing = tables(conn)
    print(f"public tables: {len(existing)} {existing}")
    if args.check:
        return 0
    if existing and args.start == 1:
        sys.exit("the database is not empty; use --from N to apply only the new files")
    conn.rollback()
    files = [f for f in sorted((ROOT / "db" / "migrations").glob("[0-9]*.sql"))
             if int(f.name[:4]) >= args.start]
    for f in files:
        try:
            with conn, conn.cursor() as cur:
                cur.execute(f.read_text(encoding="utf-8"))
        except psycopg2.Error as exc:
            print(f"FAILED  {f.name}: {exc}", file=sys.stderr)
            return 1
        print(f"ok      {f.name}")
    print(f"{len(files)} applied; public tables: {tables(conn)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
