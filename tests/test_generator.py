import json
import unittest
from pathlib import Path

from src.generator import generate_batch

class GeneratorTests(unittest.TestCase):
    def test_matches_demo_fixtures(self):
        for batch in ('A', 'B', 'C'):
            rows = generate_batch(batch)
            expected = [json.loads(line) for line in (Path('demo/fixtures') / f'{batch}.ndjson').read_text(encoding='utf8').splitlines()]
            self.assertEqual(rows, expected)
            self.assertEqual(rows, generate_batch(batch))

    def test_unknown_batch_rejected(self):
        with self.assertRaises(ValueError):
            generate_batch('D')
