import json
import unittest

from fastapi.testclient import TestClient
from google.api_core.exceptions import BadRequest, Conflict

from src.api.main import app
from src.extractor.cloud import extract_to_landing, publish_source
from src.generator import generate_batch
from src.loader.bigquery import load_batch, load_job_id


class FakeBlob:
    def __init__(self, bucket, name, generation=None):
        self.bucket, self.name, self.generation = bucket, name, generation

    def upload_from_string(self, data, **kwargs):
        if kwargs.get('if_generation_match') != 0 or self.name in self.bucket.objects:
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
        return self.blob(name, self.objects[name][0]) if name in self.objects else None


class FakeJob:
    def __init__(self, rows=(), error=None):
        self.rows, self.error = list(rows), error

    def result(self):
        if self.error:
            raise self.error
        return self.rows


class FakeBigQuery:
    """Keeps Bronze rows and the load registry; MERGE applies staging atomically."""

    def __init__(self):
        self.jobs, self.staging, self.orders, self.loads = {}, {}, {}, {}
        self.fail_merge = False
        self.lose_load_response = False
        self.deleted = []

    def load_table_from_file(self, file, table, job_id, job_config, location):
        if job_id in self.jobs:
            raise Conflict(job_id)
        self.staging[table] = [json.loads(line) for line in file.read().decode().splitlines()]
        self.jobs[job_id] = FakeJob()
        if self.lose_load_response:
            self.lose_load_response = False
            raise TimeoutError('response lost after the job was accepted')
        return self.jobs[job_id]

    def get_job(self, job_id, location):
        return self.jobs[job_id]

    def query(self, sql, job_config, location=None):
        params = {p.name: p.value for p in job_config.query_parameters}
        if 'MERGE' not in sql:
            found = self.loads.get(params['batch_id'])
            return FakeJob([{'sha256': found[0], 'row_count': found[1]}] if found else [])
        if self.fail_merge:
            return FakeJob(error=BadRequest('simulated failure inside transaction'))
        staging = next(name for name in self.staging if name in sql)
        rows = self.staging[staging]
        if len(rows) != params['row_count'] or params['batch_id'] in self.loads:
            return FakeJob(error=BadRequest('assertion failed'))
        for row in rows:
            self.orders.setdefault((row['batch_id'], row['payload']['order_id']), row)
        self.loads[params['batch_id']] = (params['sha256'], params['row_count'])
        return FakeJob()

    def delete_table(self, table, not_found_ok):
        self.deleted.append(table)
        self.staging.pop(table, None)


def landing(batches):
    source, target, generations = FakeBucket(), FakeBucket(), {}
    with TestClient(app) as api:
        for batch in batches:
            manifest = publish_source(source, batch, generate_batch(batch))
            generations[batch] = extract_to_landing(api, source, target, batch, manifest)
    return target, generations


class BigQueryLoaderTests(unittest.TestCase):
    def test_a_and_b_twice_leave_four_orders(self):
        bucket, generations = landing('AB')
        bq = FakeBigQuery()
        for _ in range(2):
            for batch in 'AB':
                load_batch(bq, bucket, batch, generations[batch], 'p.bronze', 'us-central1')
        self.assertEqual(len(bq.orders), 4)
        self.assertEqual(set(bq.loads), {'A', 'B'})
        self.assertEqual(bq.staging, {})

    def test_repeat_reports_already_loaded(self):
        bucket, generations = landing('B')
        bq = FakeBigQuery()
        self.assertEqual(load_batch(bq, bucket, 'B', generations['B'], 'p.bronze', 'us-central1'), 'loaded')
        self.assertEqual(load_batch(bq, bucket, 'B', generations['B'], 'p.bronze', 'us-central1'),
                         'already_loaded')

    def test_c_keeps_unavailable_amount_in_bronze(self):
        bucket, generations = landing('C')
        bq = FakeBigQuery()
        load_batch(bq, bucket, 'C', generations['C'], 'p.bronze', 'us-central1')
        self.assertEqual(bq.orders[('C', 'C2')]['payload']['amount'], 'N/D')

    def test_known_batch_with_different_hash_is_rejected(self):
        bucket, generations = landing('A')
        bq = FakeBigQuery()
        bq.loads['A'] = ('0' * 64, 2)
        with self.assertRaises(ValueError):
            load_batch(bq, bucket, 'A', generations['A'], 'p.bronze', 'us-central1')
        self.assertEqual(bq.orders, {})

    def test_lost_load_response_recovers_same_job(self):
        bucket, generations = landing('A')
        bq = FakeBigQuery()
        bq.lose_load_response = True
        with self.assertRaises(TimeoutError):
            load_batch(bq, bucket, 'A', generations['A'], 'p.bronze', 'us-central1')
        self.assertEqual(load_batch(bq, bucket, 'A', generations['A'], 'p.bronze', 'us-central1'), 'loaded')
        self.assertEqual(len(bq.jobs), 1)
        self.assertEqual(len(bq.orders), 2)

    def test_failed_merge_leaves_no_orders_or_registry(self):
        bucket, generations = landing('A')
        bq = FakeBigQuery()
        bq.fail_merge = True
        with self.assertRaises(BadRequest):
            load_batch(bq, bucket, 'A', generations['A'], 'p.bronze', 'us-central1')
        self.assertEqual((bq.orders, bq.loads), ({}, {}))

    def test_tampered_landing_data_is_rejected_before_load(self):
        bucket, generations = landing('A')
        generation, data = bucket.objects['orders/A/orders.ndjson']
        bucket.objects['orders/A/orders.ndjson'] = (generation, data.replace(b'100', b'999'))
        bq = FakeBigQuery()
        with self.assertRaises(ValueError):
            load_batch(bq, bucket, 'A', generations['A'], 'p.bronze', 'us-central1')
        self.assertEqual(bq.jobs, {})

    def test_wrong_manifest_generation_fails_closed(self):
        bucket, generations = landing('A')
        bq = FakeBigQuery()
        for generation in (0, generations['A'] + 1):
            with self.assertRaises((ValueError, KeyError)):
                load_batch(bq, bucket, 'A', generation, 'p.bronze', 'us-central1')
        self.assertEqual(bq.jobs, {})

    def test_job_id_is_reproducible_per_batch_and_attempt(self):
        sha = 'a' * 64
        self.assertEqual(load_job_id('B', sha, 1), load_job_id('B', sha, 1))
        self.assertNotEqual(load_job_id('B', sha, 1), load_job_id('B', sha, 2))
        with self.assertRaises(ValueError):
            load_job_id('B', sha, 0)


if __name__ == '__main__':
    unittest.main()
