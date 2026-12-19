"""Load a verified landing batch into BigQuery Bronze (stage 08).

Steps follow docs/03-ingesta.md: pinned landing manifest, reproducible load job
into a per-batch staging table, then MERGE plus load registry in one transaction.
"""
import argparse
import hashlib
import io
import json

from google.api_core.exceptions import Conflict
from google.cloud import bigquery

BATCHES = ('A', 'B', 'C')

MERGE_SCRIPT = """
ASSERT (SELECT COUNT(*) FROM `{staging}`) = @row_count AS 'Staging row count differs from manifest';
ASSERT (SELECT COUNTIF(batch_id != @batch_id) FROM `{staging}`) = 0 AS 'Foreign batch in staging';
ASSERT (SELECT COUNT(DISTINCT JSON_VALUE(payload, '$.order_id')) FROM `{staging}`) = @row_count
  AS 'Missing or duplicate order_id';
BEGIN
  BEGIN TRANSACTION;
  ASSERT NOT EXISTS (SELECT 1 FROM `{loads}` WHERE batch_id = @batch_id) AS 'Batch already registered';
  MERGE `{orders}` T
  USING (SELECT batch_id, source_version, JSON_VALUE(payload, '$.order_id') AS order_id, payload
         FROM `{staging}`) S
  ON T.batch_id = S.batch_id AND T.order_id = S.order_id
  WHEN NOT MATCHED THEN
    INSERT (batch_id, source_version, order_id, payload, loaded_at)
    VALUES (S.batch_id, S.source_version, S.order_id, S.payload, CURRENT_TIMESTAMP());
  INSERT INTO `{loads}` (batch_id, sha256, row_count, landing_manifest_generation, loaded_at)
  VALUES (@batch_id, @sha256, @row_count, @manifest_generation, CURRENT_TIMESTAMP());
  COMMIT TRANSACTION;
EXCEPTION WHEN ERROR THEN
  ROLLBACK TRANSACTION;
  RAISE USING MESSAGE = @@error.message;
END;
"""


def read_landing(bucket, batch, manifest_generation):
    """Return the landing manifest and the exact bytes it certifies."""
    if batch not in BATCHES or type(manifest_generation) is not int or manifest_generation <= 0:
        raise ValueError('Invalid batch or manifest generation')
    blob = bucket.blob(f'orders/{batch}/manifest.json', generation=manifest_generation)
    manifest = json.loads(blob.download_as_bytes(if_generation_match=manifest_generation))
    if (not isinstance(manifest, dict) or manifest.get('batch_id') != batch
            or type(manifest.get('row_count')) is not int or manifest['row_count'] <= 0
            or type(manifest.get('object_generation')) is not int or manifest['object_generation'] <= 0
            or not isinstance(manifest.get('sha256'), str) or len(manifest['sha256']) != 64):
        raise ValueError('Invalid landing manifest')
    generation = manifest['object_generation']
    data = bucket.blob(f'orders/{batch}/orders.ndjson', generation=generation).download_as_bytes(
        if_generation_match=generation)
    if hashlib.sha256(data).hexdigest() != manifest['sha256']:
        raise ValueError('Landing data differs from manifest')
    if len(data.decode('utf-8').splitlines()) != manifest['row_count']:
        raise ValueError('Landing row count differs from manifest')
    return manifest, data


def load_job_id(batch, sha256, attempt):
    if type(attempt) is not int or attempt <= 0:
        raise ValueError('Invalid attempt')
    return f'pg_load_{batch}_{sha256[:16]}_{attempt}'


def _registered(client, loads, batch):
    config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter('batch_id', 'STRING', batch)])
    rows = list(client.query(f'SELECT sha256, row_count FROM `{loads}` WHERE batch_id = @batch_id',
                             job_config=config).result())
    return (rows[0]['sha256'], rows[0]['row_count']) if rows else None


def _load_staging(client, data, staging, job_id, location):
    config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        max_bad_records=0,
        schema=[bigquery.SchemaField('batch_id', 'STRING', mode='REQUIRED'),
                bigquery.SchemaField('source_version', 'INTEGER', mode='REQUIRED'),
                bigquery.SchemaField('payload', 'JSON', mode='REQUIRED')])
    try:
        job = client.load_table_from_file(io.BytesIO(data), staging, job_id=job_id,
                                          job_config=config, location=location)
    except Conflict:
        job = client.get_job(job_id, location=location)
    job.result()


def load_batch(client, bucket, batch, manifest_generation, dataset, location, attempt=1):
    """Load once per batch; a repeated identical batch returns already_loaded."""
    manifest, data = read_landing(bucket, batch, manifest_generation)
    sha256, row_count = manifest['sha256'], manifest['row_count']
    orders, loads = f'{dataset}.orders_raw', f'{dataset}.loads'
    existing = _registered(client, loads, batch)
    if existing is not None:
        if existing != (sha256, row_count):
            raise ValueError('Known batch has different content')
        return 'already_loaded'
    staging = f'{dataset}._load_{batch}_{sha256[:12]}'
    _load_staging(client, data, staging, load_job_id(batch, sha256, attempt), location)
    config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter('batch_id', 'STRING', batch),
        bigquery.ScalarQueryParameter('sha256', 'STRING', sha256),
        bigquery.ScalarQueryParameter('row_count', 'INT64', row_count),
        bigquery.ScalarQueryParameter('manifest_generation', 'INT64', manifest_generation)])
    client.query(MERGE_SCRIPT.format(staging=staging, orders=orders, loads=loads),
                 job_config=config, location=location).result()
    client.delete_table(staging, not_found_ok=True)
    return 'loaded'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch', choices=BATCHES)
    parser.add_argument('--landing-bucket', required=True)
    parser.add_argument('--manifest-generation', required=True, type=int)
    parser.add_argument('--dataset', required=True, help='project.dataset of Bronze')
    parser.add_argument('--location', required=True)
    parser.add_argument('--attempt', type=int, default=1)
    args = parser.parse_args()
    from google.cloud import storage
    bucket = storage.Client().bucket(args.landing_bucket)
    status = load_batch(bigquery.Client(), bucket, args.batch, args.manifest_generation,
                        args.dataset, args.location, args.attempt)
    print(json.dumps({'batch_id': args.batch, 'status': status}))


if __name__ == '__main__':
    main()
