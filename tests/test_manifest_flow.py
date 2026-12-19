import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from src.api.main import app
from src.extractor import local


class ManifestFlowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "orders.ndjson"

    def test_source_manifest_controls_success_and_repetition(self):
        with TestClient(app) as client:
            manifest = client.get('/manifest', params={'batch': 'B'}).json()
            self.assertEqual(manifest, {'batch_id': 'B', 'row_count': 2})
            local.extract_and_publish(client, 'B', self.output)
            first = self.output.read_text(encoding='utf-8')
            local.extract_and_publish(client, 'B', self.output)
        self.assertEqual(len(first.splitlines()), 2)
        self.assertEqual(self.output.read_text(encoding='utf-8'), first)

    def test_truncated_response_does_not_publish(self):
        def handler(request):
            if request.url.path == '/manifest':
                return httpx.Response(200, json={'batch_id': 'A', 'row_count': 2})
            return httpx.Response(200, json={'batch': 'A', 'page': 1,
                'items': [{'batch_id': 'A', 'payload': {'order_id': 'A1'}}], 'next_page': None})
        with httpx.Client(transport=httpx.MockTransport(handler), base_url='http://test') as client:
            with self.assertRaises(ValueError):
                local.extract_and_publish(client, 'A', self.output)
        self.assertFalse(self.output.exists())

    def test_missing_or_invalid_source_manifest_does_not_publish(self):
        cases = [None, {}, {'batch_id': 'B', 'row_count': 2},
                 {'batch_id': 'A', 'row_count': 0}, {'batch_id': 'A', 'row_count': True}]
        for body in cases:
            with self.subTest(body=body):
                def handler(request):
                    if body is None:
                        return httpx.Response(404)
                    return httpx.Response(200, json=body)
                with httpx.Client(transport=httpx.MockTransport(handler), base_url='http://test') as client:
                    with self.assertRaises((ValueError, httpx.HTTPStatusError)):
                        local.extract_and_publish(client, 'A', self.output)
                self.assertFalse(self.output.exists())

    def test_repetition_does_not_rewrite_published_output(self):
        with TestClient(app) as client:
            local.extract_and_publish(client, 'B', self.output)
            with patch.object(Path, 'write_text', side_effect=OSError('unexpected rewrite')):
                local.extract_and_publish(client, 'B', self.output)
        self.assertEqual(len(self.output.read_text(encoding='utf-8').splitlines()), 2)

    def test_failed_atomic_publish_leaves_no_partial_output(self):
        with TestClient(app) as client:
            operation = 'rename' if os.name == 'nt' else 'link'
            with patch(f'src.extractor.local.os.{operation}', side_effect=OSError('disk failure')):
                with self.assertRaises(OSError):
                    local.extract_and_publish(client, 'A', self.output)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.output.parent.glob('*.tmp')), [])

    def test_competing_publications_do_not_overwrite_different_content(self):
        import concurrent.futures
        def publish(value):
            try:
                local.publish_atomic(self.output, value)
                return 'ok'
            except ValueError:
                return 'conflict'
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(publish, ['first\n', 'second\n']))
        self.assertCountEqual(results, ['ok', 'conflict'])
        self.assertIn(self.output.read_text(), ['first\n', 'second\n'])

