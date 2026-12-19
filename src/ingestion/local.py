"""Load an extractor NDJSON artifact into local SQLite Bronze."""

import argparse
from contextlib import closing
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import sqlite3


@dataclass(frozen=True)
class Manifest:
    batch_id: str
    sha256: str
    row_count: int


def reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def read_artifact(batch_id, source):
    content = source.read_bytes()
    rows = []
    seen = set()
    lines = content.decode("utf-8").removesuffix("\n").split("\n") if content else []
    for number, line in enumerate(lines, start=1):
        try:
            row = json.loads(line, parse_constant=reject_constant)
        except ValueError as exc:
            raise ValueError(f"Invalid JSON on line {number}: {exc}") from exc
        if not isinstance(row, dict) or row.get("batch_id") != batch_id:
            raise ValueError(f"Invalid batch on line {number}")
        version = row.get("source_version")
        payload = row.get("payload")
        order_id = payload.get("order_id") if isinstance(payload, dict) else None
        if type(version) is not int or not isinstance(order_id, str) or not order_id.strip():
            raise ValueError(f"Invalid order envelope on line {number}")
        if order_id in seen:
            raise ValueError(f"Duplicate order ID on line {number}")
        seen.add(order_id)
        rows.append((batch_id, version, order_id, line))
    if not rows:
        raise ValueError("Empty batch")
    return Manifest(batch_id, hashlib.sha256(content).hexdigest(), len(rows)), rows


def load_batch(batch_id, source, database):
    manifest, rows = read_artifact(batch_id, source)
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS orders_raw (
                batch_id TEXT NOT NULL,
                source_version INTEGER NOT NULL,
                order_id TEXT PRIMARY KEY NOT NULL,
                raw_json TEXT NOT NULL,
                payload TEXT GENERATED ALWAYS AS (json_extract(raw_json, '$.payload')) VIRTUAL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS loads (
                batch_id TEXT PRIMARY KEY NOT NULL,
                sha256 TEXT NOT NULL,
                row_count INTEGER NOT NULL
            )
        """)
        existing = connection.execute(
            "SELECT sha256, row_count FROM loads WHERE batch_id = ?", (batch_id,),
        ).fetchone()
        if existing is not None:
            if existing != (manifest.sha256, manifest.row_count):
                raise ValueError("Known batch has different content")
            return manifest, "already_loaded"
        connection.executemany(
            "INSERT INTO orders_raw (batch_id, source_version, order_id, raw_json) VALUES (?, ?, ?, ?)",
            rows,
        )
        connection.execute(
            "INSERT INTO loads (batch_id, sha256, row_count) VALUES (?, ?, ?)",
            (batch_id, manifest.sha256, manifest.row_count),
        )
        return manifest, "loaded"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=("A", "B", "C"))
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("--database", type=Path, default=Path("local-data/bronze.sqlite3"))
    args = parser.parse_args()
    source = args.source or Path("local-data") / args.batch / "orders.ndjson"
    try:
        manifest, status = load_batch(args.batch, source, args.database)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps({"manifest": asdict(manifest), "status": status}, sort_keys=True))


if __name__ == "__main__":
    main()
