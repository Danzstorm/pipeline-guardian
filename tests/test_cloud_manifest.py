import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient
from src.api.main import app
from src.generator import generate_batch


class FakeBlob:
    def __init__(self, bucket, name, generation=None):
        self.bucket, self.name, self.generation = bucket, name, generation

    def upload_from_string(self, data, **kwargs):
        if kwargs.get('if_generation_match') != 0:
            raise AssertionError('missing create-only condition')
        if self.name in self.bucket.objects:
            raise FileExistsError(self.name)
        self.generation = len(self.bucket.objects) + 1
        self.bucket.objects[self.name] = (self.generation, data.encode())

    def download_as_bytes(self, if_generation_match=None):
        generation, data = self.bucket.objects[self.name]
        if generation != if_generation_match or generation != self.generation:
            raise ValueError('generation mismatch')
        return data


class FakeBucket:
    def __init__(self):
        self.objects = {}

    def blob(self, name, generation=None):
        return FakeBlob(self, name, generation)

    def get_blob(self, name):
        if name not in self.objects:
            return None
        return self.blob(name, self.objects[name][0])


class CloudManifestTests(unittest.TestCase):
    def test_generator_cloud_entrypoint_reuses_producer_manifest(self):
        from src.generator.cloud import generate_to_source
        bucket = FakeBucket()
        first = generate_to_source(bucket, 'B')
        self.assertEqual(first, generate_to_source(bucket, 'B'))
        self.assertIn('orders/B/source.ndjson', bucket.objects)
        self.assertIn('orders/B/manifest.json', bucket.objects)

    def test_generator_cloud_rejects_invalid_batch_before_write(self):
        from src.generator.cloud import generate_to_source
        bucket = FakeBucket()
        with self.assertRaises(ValueError):
            generate_to_source(bucket, 'unknown')
        self.assertEqual(bucket.objects, {})
    def test_authenticated_landing_entrypoint_uses_audience_and_bearer(self):
        import httpx
        from src.extractor.cloud import publish_source, run_landing
        source, landing = FakeBucket(), FakeBucket()
        generation = publish_source(source, 'A', generate_batch('A'))
        calls, audiences = [], []
        with TestClient(app) as api:
            def dispatch(request):
                calls.append(request.headers.get('authorization'))
                response = api.get(str(request.url.path), params=dict(request.url.params))
                return httpx.Response(response.status_code, content=response.content,
                                      headers=dict(response.headers))
            result = run_landing('https://api.example', 'https://audience.example', source, landing,
                                 'A', generation, lambda audience: audiences.append(audience) or 'token',
                                 httpx.MockTransport(dispatch))
        self.assertGreater(result, 0)
        self.assertEqual(audiences, ['https://audience.example'])
        self.assertTrue(calls and all(value == 'Bearer token' for value in calls))
        self.assertIn('orders/A/manifest.json', landing.objects)

    def test_insecure_url_or_empty_token_does_not_publish(self):
        from src.extractor.cloud import run_landing
        source, landing = FakeBucket(), FakeBucket()
        for url, provider in [('http://api.example', lambda _: 'token'),
                              ('https://api.example', lambda _: '')]:
            with self.assertRaises(ValueError):
                run_landing(url, 'https://audience.example', source, landing, 'A', 1, provider)
        self.assertEqual(landing.objects, {})
    def test_verified_extraction_publishes_to_landing_and_retries(self):
        from src.extractor.cloud import publish_source, extract_to_landing
        source, landing = FakeBucket(), FakeBucket()
        generation = publish_source(source, 'A', generate_batch('A'))
        with TestClient(app) as client:
            first = extract_to_landing(client, source, landing, 'A', generation)
            second = extract_to_landing(client, source, landing, 'A', generation)
        self.assertEqual(first, second)
        self.assertIn('orders/A/orders.ndjson', landing.objects)
        self.assertIn('orders/A/manifest.json', landing.objects)

    def test_bad_source_never_publishes_landing(self):
        from src.extractor.cloud import publish_source, extract_to_landing
        source, landing = FakeBucket(), FakeBucket()
        changed = generate_batch('A')
        changed[0]['payload']['order_id'] = 'bad'
        generation = publish_source(source, 'A', changed)
        with TestClient(app) as client, self.assertRaises(ValueError):
            extract_to_landing(client, source, landing, 'A', generation)
        self.assertEqual(landing.objects, {})
    def test_timeout_after_success_recovers(self):
        from src.extractor.cloud import publish_source
        from unittest.mock import patch
        original = FakeBlob.upload_from_string
        def timeout_after_upload(blob, *args, **kwargs):
            original(blob, *args, **kwargs)
            raise TimeoutError('unknown outcome')
        bucket = FakeBucket()
        with patch.object(FakeBlob, 'upload_from_string', timeout_after_upload):
            generation = publish_source(bucket, 'A', generate_batch('A'))
        self.assertGreater(generation, 0)

    def test_conflicting_manifest_is_rejected(self):
        from src.extractor.cloud import publish_source
        bucket = FakeBucket()
        publish_source(bucket, 'A', generate_batch('A'))
        bucket.objects['orders/A/manifest.json'] = (2, b'other')
        with self.assertRaises(ValueError):
            publish_source(bucket, 'A', generate_batch('A'))

    def test_cloud_entrypoint_extracts_using_explicit_generation(self):
        from src.extractor.cloud import publish_source, run_extract
        bucket = FakeBucket()
        generation = publish_source(bucket, 'B', generate_batch('B'))
        with tempfile.TemporaryDirectory() as directory, TestClient(app) as client:
            path = Path(directory) / 'orders.ndjson'
            self.assertEqual(run_extract(client, bucket, 'B', generation, path), 2)
            self.assertTrue(path.exists())

    def test_retry_after_partial_and_conflicting_source(self):
        from src.extractor.cloud import publish_source
        bucket = FakeBucket()
        generation = publish_source(bucket, 'A', generate_batch('A'))
        del bucket.objects['orders/A/manifest.json']
        self.assertEqual(publish_source(bucket, 'A', generate_batch('A')), generation)
        self.assertEqual(publish_source(bucket, 'A', generate_batch('A')), generation)
        changed = generate_batch('A')
        changed[0]['payload']['order_id'] = 'different'
        with self.assertRaises(ValueError):
            publish_source(bucket, 'A', changed)

    def test_source_manifest_producer_and_extractor_flow(self):
        from src.extractor.cloud import publish_source, extract_from_source
        bucket = FakeBucket()
        generation = publish_source(bucket, 'B', generate_batch('B'))
        with tempfile.TemporaryDirectory() as directory, TestClient(app) as client:
            path = Path(directory) / 'orders.ndjson'
            self.assertEqual(extract_from_source(client, bucket, 'B', generation, path), 2)
            self.assertEqual(len(path.read_text().splitlines()), 2)

    def test_wrong_generation_or_missing_manifest_fails_closed(self):
        from src.extractor.cloud import publish_source, extract_from_source
        bucket = FakeBucket()
        generation = publish_source(bucket, 'A', generate_batch('A'))
        with tempfile.TemporaryDirectory() as directory, TestClient(app) as client:
            path = Path(directory) / 'orders.ndjson'
            for batch, gen in [('A', generation + 1), ('B', generation)]:
                with self.assertRaises((ValueError, KeyError)):
                    extract_from_source(client, bucket, batch, gen, path)
                self.assertFalse(path.exists())

    def test_manifest_count_alone_does_not_allow_different_data(self):
        from src.extractor.cloud import publish_source, extract_from_source
        bucket = FakeBucket()
        changed = generate_batch('A')
        changed[0]['payload']['order_id'] = 'wrong'
        generation = publish_source(bucket, 'A', changed)
        with tempfile.TemporaryDirectory() as directory, TestClient(app) as client:
            path = Path(directory) / 'orders.ndjson'
            with self.assertRaises(ValueError):
                extract_from_source(client, bucket, 'A', generation, path)
            self.assertFalse(path.exists())

    def test_missing_source_generation_blocks_publication(self):
        from src.extractor.cloud import publish_source, extract_from_source
        bucket = FakeBucket()
        generation = publish_source(bucket, 'B', generate_batch('B'))
        del bucket.objects['orders/B/source.ndjson']
        with tempfile.TemporaryDirectory() as directory, TestClient(app) as client:
            path = Path(directory) / 'orders.ndjson'
            with self.assertRaises(KeyError):
                extract_from_source(client, bucket, 'B', generation, path)
            self.assertFalse(path.exists())
