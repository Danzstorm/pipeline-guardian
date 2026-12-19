from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


FIXTURES = Path(__file__).resolve().parents[1] / "demo" / "fixtures"


class IngestionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.database = self.root / "bronze.sqlite3"

    def load(self, batch, path=None):
        return subprocess.run(
            [sys.executable, "-m", "src.ingestion.local", batch,
             str(path or FIXTURES / f"{batch}.ndjson"), "--database", str(self.database)],
            capture_output=True, text=True,
        )

    def query(self, sql):
        with closing(sqlite3.connect(self.database)) as database, database:
            return database.execute(sql).fetchall()

    def assert_loaded(self, batch, path=None):
        result = self.load(batch, path)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_same_batches_loaded_twice_keep_four_records(self):
        for expected_status in ("loaded", "already_loaded"):
            for batch in ("A", "B"):
                report = self.assert_loaded(batch)
                self.assertEqual(report["status"], expected_status)
                self.assertEqual(report["manifest"], {
                    "batch_id": batch,
                    "row_count": 2,
                    "sha256": hashlib.sha256((FIXTURES / f"{batch}.ndjson").read_bytes()).hexdigest(),
                })
        self.assertEqual(self.query("SELECT COUNT(*) FROM orders_raw"), [(4,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM loads"), [(2,)])

    def test_bronze_preserves_invalid_business_value_for_investigation(self):
        self.assert_loaded("C")
        [row] = self.query("SELECT payload FROM orders_raw WHERE order_id = 'C2'")
        self.assertEqual(json.loads(row[0])["amount"], "N/D")

    def test_rejects_changed_content_for_known_batch(self):
        self.assert_loaded("A")
        changed = self.root / "changed.ndjson"
        changed.write_bytes((FIXTURES / "A.ndjson").read_bytes().replace(b'"PEN"', b'"USD"'))
        result = self.load("A", changed)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("different content", result.stderr)
        self.assertEqual(self.query("SELECT COUNT(*) FROM orders_raw"), [(2,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM loads"), [(1,)])

    def test_rejects_invalid_input_without_writing_any_rows(self):
        self.assert_loaded("A")
        valid = (FIXTURES / "B.ndjson").read_bytes().splitlines()[0] + b"\n"
        cases = {
            "empty": b"",
            "malformed": valid + b"{not json}\n",
            "duplicate": valid * 2,
            "wrong_batch": valid.replace(b'"B"', b'"C"'),
            "non_json_number": valid.replace(b'"PEN"', b'NaN'),
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                invalid = self.root / f"{name}.ndjson"
                invalid.write_bytes(content)
                self.assertNotEqual(self.load("B", invalid).returncode, 0)
                self.assertEqual(self.query("SELECT COUNT(*) FROM orders_raw"), [(2,)])
                self.assertEqual(self.query("SELECT COUNT(*) FROM loads"), [(1,)])

    def test_rolls_back_bronze_when_load_record_cannot_be_committed(self):
        self.assert_loaded("A")
        self.query("""
            CREATE TRIGGER reject_load BEFORE INSERT ON loads
            WHEN NEW.batch_id = 'B'
            BEGIN SELECT RAISE(ABORT, 'blocked load record'); END
        """)
        result = self.load("B")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("blocked load record", result.stderr)
        self.assertEqual(self.query("SELECT COUNT(*) FROM orders_raw"), [(2,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM loads"), [(1,)])
        self.query("DROP TRIGGER reject_load")
        self.assert_loaded("B")
        self.assertEqual(self.query("SELECT COUNT(*) FROM orders_raw"), [(4,)])
