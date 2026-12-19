import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1] / 'dataform'
DATAFORM = shutil.which('dataform')
V1_EXPRESSION = ("CASE source_version WHEN 1 THEN SAFE_CAST(JSON_VALUE(payload, '$.total_amount') "
                 "AS NUMERIC) ELSE NULL END")


def compile_graph(project, batch):
    result = subprocess.run([DATAFORM, 'compile', '--json', f'--vars=batch={batch}', str(project)],
                            capture_output=True, text=True, encoding='utf-8', timeout=180)
    if result.returncode != 0:
        raise RuntimeError(result.stderr or result.stdout)
    return json.loads(result.stdout[result.stdout.index('{'):])


def name(target):
    return f"{target['schema']}.{target['name']}"


def ancestors(graph, node):
    edges = {name(a['target']): [name(d) for d in a.get('dependencyTargets', [])]
             for a in graph['tables'] + graph['assertions']}
    seen, pending = set(), list(edges.get(node, []))
    while pending:
        current = pending.pop()
        if current not in seen:
            seen.add(current)
            pending.extend(edges.get(current, []))
    return seen


def staging_query(graph):
    return next(t['query'] for t in graph['tables'] if name(t['target']) == 'staging.stg_orders')


@unittest.skipIf(DATAFORM is None, 'Dataform CLI not installed (npm i -g @dataform/cli@3.2.1)')
class DataformGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = compile_graph(PROJECT, 'B')

    def test_compiles_without_graph_errors(self):
        self.assertFalse(self.graph.get('graphErrors', {}).get('compilationErrors'))

    def test_every_assertion_gates_silver_and_gold(self):
        assertions = {name(a['target']) for a in self.graph['assertions']}
        self.assertEqual(len(assertions), 9)
        for table in self.graph['tables']:
            if table['target']['schema'] in ('silver', 'gold'):
                self.assertLessEqual(assertions, ancestors(self.graph, name(table['target'])),
                                     name(table['target']))

    def test_gold_reads_only_silver(self):
        gold = next(t for t in self.graph['tables'] if name(t['target']) == 'gold.sales_by_batch')
        self.assertEqual([name(d) for d in gold['dependencyTargets']], ['silver.orders'])
        self.assertEqual(gold['uniqueKey'], ['batch_id', 'currency'])

    def test_silver_merges_by_order(self):
        silver = next(t for t in self.graph['tables'] if name(t['target']) == 'silver.orders')
        self.assertEqual(silver['type'], 'incremental')
        self.assertEqual(silver['uniqueKey'], ['order_id'])

    def test_v1_transform_is_the_documented_starting_point(self):
        query = staging_query(self.graph)
        self.assertIn(V1_EXPRESSION, query)
        self.assertIn("WHERE batch_id = 'B'", query)
        self.assertNotIn("'$.amount'", query)

    def test_unknown_batch_does_not_compile(self):
        for batch in ('X', ''):
            with self.assertRaises(RuntimeError):
                compile_graph(PROJECT, batch)

    def test_candidate_only_adds_contract_v2_mapping(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / 'dataform'
            shutil.copytree(PROJECT, project, ignore=shutil.ignore_patterns('node_modules', '.df-credentials.json'))
            shutil.copy(project / 'candidates' / 'amount.js', project / 'includes' / 'amount.js')
            graph = compile_graph(project, 'B')
        query = staging_query(graph)
        self.assertIn("WHEN 1 THEN SAFE_CAST(JSON_VALUE(payload, '$.total_amount') AS NUMERIC)", query)
        self.assertIn("WHEN 2 THEN SAFE_CAST(JSON_VALUE(payload, '$.amount') AS NUMERIC)", query)
        self.assertEqual(len(graph['assertions']), 9)


if __name__ == '__main__':
    unittest.main()
