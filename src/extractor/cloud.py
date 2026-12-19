"""Producer-owned GCS manifest and generation-pinned local extraction.

The caller supplies an authenticated google.cloud.storage Bucket. Access control,
retention and generation handoff must be enforced outside this module.
"""
import hashlib
import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from src.extractor.local import extract, publish_atomic


def _content(rows):
    return ''.join(json.dumps(row, sort_keys=True) + '\n' for row in rows)


def _create_or_recover(bucket, name, data, content_type):
    blob = bucket.blob(name)
    try:
        blob.upload_from_string(data, content_type=content_type, if_generation_match=0)
    except Exception:
        existing = bucket.get_blob(name)
        if existing is None:
            raise
        generation = existing.generation
        if type(generation) is not int or generation <= 0:
            raise ValueError('Missing existing generation')
        pinned = bucket.blob(name, generation=generation)
        if pinned.download_as_bytes(if_generation_match=generation) != data.encode('utf-8'):
            raise ValueError('Conflicting existing object')
        return generation
    if type(blob.generation) is not int or blob.generation <= 0:
        raise ValueError('Missing object generation')
    return blob.generation


def publish_source(bucket, batch, rows):
    """Publish a producer's data and control objects with create-only writes."""
    if batch not in ('A', 'B', 'C') or not rows:
        raise ValueError('Invalid source batch')
    if any(row.get('batch_id') != batch for row in rows):
        raise ValueError('Incorrect source batch')
    data = _content(rows)
    generation = _create_or_recover(bucket, f'orders/{batch}/source.ndjson', data, 'application/x-ndjson')
    manifest = {'batch_id': batch, 'row_count': len(rows),
                'source_generation': generation,
                'sha256': hashlib.sha256(data.encode('utf-8')).hexdigest()}
    return _create_or_recover(bucket, f'orders/{batch}/manifest.json',
                              json.dumps(manifest, sort_keys=True), 'application/json')


def extract_from_source(client, bucket, batch, manifest_generation, path):
    """Validate pages against the exact producer manifest version before publish."""
    if batch not in ('A', 'B', 'C') or type(manifest_generation) is not int or manifest_generation <= 0:
        raise ValueError('Invalid batch or manifest generation')
    blob = bucket.blob(f'orders/{batch}/manifest.json', generation=manifest_generation)
    manifest = json.loads(blob.download_as_bytes(if_generation_match=manifest_generation))
    if (not isinstance(manifest, dict) or manifest.get('batch_id') != batch
            or type(manifest.get('row_count')) is not int or manifest['row_count'] <= 0
            or type(manifest.get('source_generation')) is not int or manifest['source_generation'] <= 0
            or not isinstance(manifest.get('sha256'), str) or len(manifest['sha256']) != 64):
        raise ValueError('Invalid producer manifest')
    source_generation = manifest['source_generation']
    source = bucket.blob(f'orders/{batch}/source.ndjson', generation=source_generation)
    source_data = source.download_as_bytes(if_generation_match=source_generation)
    if hashlib.sha256(source_data).hexdigest() != manifest['sha256']:
        raise ValueError('Source data differs from producer manifest')
    rows = extract(client, batch, size=1, expected_count=manifest['row_count'])
    data = _content(rows)
    if hashlib.sha256(data.encode('utf-8')).hexdigest() != manifest['sha256']:
        raise ValueError('Extracted data differs from producer manifest')
    publish_atomic(path, data)
    return len(rows)


def run_extract(client, bucket, batch, manifest_generation, path):
    return extract_from_source(client, bucket, batch, manifest_generation, path)


def extract_to_landing(client, source_bucket, landing_bucket, batch, manifest_generation):
    """Publish a completion manifest only after validated, create-only data upload."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'orders.ndjson'
        count = extract_from_source(client, source_bucket, batch, manifest_generation, path)
        data = path.read_text(encoding='utf-8')
    object_generation = _create_or_recover(landing_bucket, f'orders/{batch}/orders.ndjson',
                                           data, 'application/x-ndjson')
    manifest = {'batch_id': batch, 'row_count': count,
                'sha256': hashlib.sha256(data.encode('utf-8')).hexdigest(),
                'object_generation': object_generation,
                'source_manifest_generation': manifest_generation}
    generation = _create_or_recover(landing_bucket, f'orders/{batch}/manifest.json',
                                    json.dumps(manifest, sort_keys=True), 'application/json')
    return generation


def run_landing(api_url, audience, source_bucket, landing_bucket, batch, manifest_generation,
                token_provider, transport=None):
    import httpx
    url = urlsplit(api_url)
    aud = urlsplit(audience)
    if (url.scheme != 'https' or not url.netloc or url.username or url.password
            or url.query or url.fragment or aud.scheme != 'https' or not aud.netloc):
        raise ValueError('An HTTPS API URL and audience are required')
    token = token_provider(audience)
    if not isinstance(token, str) or not token.strip():
        raise ValueError('Missing identity token')
    with httpx.Client(base_url=api_url, timeout=10, trust_env=False, follow_redirects=False,
                      headers={'Authorization': f'Bearer {token}'}, transport=transport) as client:
        return extract_to_landing(client, source_bucket, landing_bucket, batch, manifest_generation)


def google_identity_token(audience):
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import fetch_id_token
    return fetch_id_token(Request(), audience)


if __name__ == '__main__':
    import argparse
    import httpx
    from google.cloud import storage

    parser = argparse.ArgumentParser(description='Extract using a pinned GCS source manifest')
    parser.add_argument('batch', choices=['A', 'B', 'C'])
    parser.add_argument('--bucket', required=True)
    parser.add_argument('--manifest-generation', required=True, type=int)
    parser.add_argument('--api-url', required=True)
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument('--output')
    destination.add_argument('--landing-bucket')
    parser.add_argument('--audience')
    args = parser.parse_args()
    gcs = storage.Client()
    if args.landing_bucket:
        if not args.audience:
            parser.error('--audience is required with --landing-bucket')
        generation = run_landing(args.api_url, args.audience, gcs.bucket(args.bucket),
                                 gcs.bucket(args.landing_bucket), args.batch,
                                 args.manifest_generation, google_identity_token)
        print(f'Landing manifest generation: {generation}')
    else:
        with httpx.Client(base_url=args.api_url, timeout=10, trust_env=False) as client:
            count = run_extract(client, gcs.bucket(args.bucket), args.batch,
                                args.manifest_generation, args.output)
        print(f'{count} records published to {args.output}')
