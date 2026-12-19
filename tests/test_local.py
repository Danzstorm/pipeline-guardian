import unittest
import subprocess
import sys
import httpx
from fastapi.testclient import TestClient
from src.api.main import app
from src.extractor.local import extract


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_pages(self):
        rows = extract(self.client, "B", size=1)
        self.assertEqual([r["payload"]["order_id"] for r in rows], ["B1", "B2"])
        self.assertEqual(rows[0]["payload"]["amount"], "159.90")

    def test_retry(self):
        self.assertEqual(self.client.get("/orders?batch=A&fail=true").status_code, 503)
        self.assertEqual(extract(self.client, "A", inject_503=True), extract(self.client, "A"))

    def test_bad_batch(self):
        self.assertEqual(self.client.get("/orders?batch=D").status_code, 422)

    def test_c_preserved(self):
        self.assertEqual(extract(self.client,"C")[1]["payload"]["amount"], "N/D")

    def test_stops(self):
        calls = []
        def fail(req):
            calls.append(req)
            return httpx.Response(503)
        with httpx.Client(transport=httpx.MockTransport(fail),base_url="http://test") as client:
            with self.assertRaises(httpx.HTTPStatusError):
                extract(client, "B")
        self.assertEqual(len(calls), 2)

    def test_totals(self):
        result = subprocess.check_output([sys.executable,"demo/comprobar.py"],text=True)
        self.assertIn("B BLOQUEADO 200.00",result)
        self.assertIn("C BLOQUEADO BLOQUEADO",result)
