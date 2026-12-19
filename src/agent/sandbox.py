"""Real backends for the agent tools: aggregate profiling and Dataform sandbox runs."""
from pathlib import Path
import shutil
import subprocess
import tempfile

from src.agent.tools import TRANSFORM_FILE, sha256

PROFILE_SQL = """
SELECT CAST(source_version AS STRING) AS version, key,
       COUNT(*) AS present,
       COUNTIF(JSON_TYPE(payload[key]) = 'number') AS as_number,
       COUNTIF(JSON_TYPE(payload[key]) = 'string') AS as_string,
       COUNTIF(JSON_TYPE(payload[key]) = 'string'
               AND SAFE_CAST(JSON_VALUE(payload[key]) AS NUMERIC) IS NULL) AS non_numeric_strings
FROM `{table}`, UNNEST(JSON_KEYS(payload)) AS key
WHERE batch_id = @batch_id
GROUP BY version, key
ORDER BY version, key
"""


class BigQueryProfiler:
    """Counts of keys and JSON types per version. Never returns values."""

    def __init__(self, client, table):
        self.client, self.table = client, table

    def __call__(self, batch):
        from google.cloud import bigquery
        config = bigquery.QueryJobConfig(query_parameters=[
            bigquery.ScalarQueryParameter('batch_id', 'STRING', batch)])
        profile = {}
        for row in self.client.query(PROFILE_SQL.format(table=self.table), job_config=config).result():
            profile.setdefault(row['version'], {})[row['key']] = {
                'present': row['present'], 'number': row['as_number'], 'string': row['as_string'],
                'non_numeric_strings': row['non_numeric_strings']}
        return {'batch_id': batch, 'by_version': profile}


class DataformSandboxValidator:
    """Run the candidate for A, B and C under a unique dataset suffix, then drop the sandbox."""

    def __init__(self, project_dir, client, project_id, dataform='dataform', batches=('A', 'B', 'C')):
        self.project_dir, self.client, self.project_id = Path(project_dir), client, project_id
        self.dataform, self.batches = shutil.which(dataform) or dataform, batches

    def __call__(self, transform_text):
        suffix = f'sbx_{sha256(transform_text)[:10]}'
        results = {}
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / 'dataform'
            shutil.copytree(self.project_dir, project, ignore=shutil.ignore_patterns('node_modules'))
            (project / TRANSFORM_FILE).write_text(transform_text, encoding='utf-8', newline='\n')
            try:
                for batch in self.batches:
                    run = subprocess.run([self.dataform, 'run', str(project), f'--vars=batch={batch}',
                                          f'--schema-suffix={suffix}'],
                                         capture_output=True, text=True, timeout=600)
                    results[batch] = {'passed': run.returncode == 0, 'total': None}
                for row in self.client.query(
                        f'SELECT batch_id, CAST(total_amount AS STRING) AS total '
                        f'FROM `{self.project_id}.gold_{suffix}.sales_by_batch`').result():
                    if results.get(row['batch_id'], {}).get('passed'):
                        results[row['batch_id']]['total'] = row['total']
            finally:
                for layer in ('staging', 'silver', 'gold', 'ops'):
                    self.client.delete_dataset(f'{self.project_id}.{layer}_{suffix}',
                                               delete_contents=True, not_found_ok=True)
        return results
