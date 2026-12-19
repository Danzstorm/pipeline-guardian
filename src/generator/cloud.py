"""Publish deterministic source batches and producer-owned manifests."""
import argparse

from src.extractor.cloud import publish_source
from src.generator import generate_batch


def generate_to_source(bucket, batch):
    return publish_source(bucket, batch, generate_batch(batch))


def main():
    parser = argparse.ArgumentParser(description='Publish a source batch to Cloud Storage')
    parser.add_argument('batch', choices=['A', 'B', 'C'])
    parser.add_argument('--bucket', required=True)
    args = parser.parse_args()
    from google.cloud import storage
    generation = generate_to_source(storage.Client().bucket(args.bucket), args.batch)
    print(f'Source manifest generation: {generation}')


if __name__ == '__main__':
    main()
