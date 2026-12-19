import unittest
import httpx
from src.extractor.local import extract


class ExtractorGuardTests(unittest.TestCase):
    def test_rejects_truncated_batch_against_independent_count(self):
        def handler(request):
            return httpx.Response(200, json={"batch": "A", "page": 1,
                "items": [{"batch_id": "A", "payload": {"order_id": "1"}}],
                "next_page": None})
        with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://test") as client:
            with self.assertRaises(ValueError):
                extract(client, "A", expected_count=2)

    def test_normal_request_omits_fault_injection_parameter(self):
        def handler(request):
            self.assertNotIn("fail", request.url.params)
            return httpx.Response(200, json={"batch": "A", "page": 1,
                "items": [{"batch_id": "A", "payload": {"order_id": "1"}}],
                "next_page": None})
        with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://test") as client:
            self.assertEqual(len(extract(client, "A", expected_count=1)), 1)
