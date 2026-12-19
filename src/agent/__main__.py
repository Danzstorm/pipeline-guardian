"""Run one incident against real BigQuery, a Dataform sandbox and Gemini via ADK.

python -m src.agent --event '{"incident_id":"sales-b-001",...}' --output proposal.json
"""
import argparse
import json
import os
from pathlib import Path

from src.agent.adk import AdkModel
from src.agent.sandbox import BigQueryProfiler, DataformSandboxValidator
from src.agent.session import IncidentRegistry, run_incident
from src.agent.tools import TRANSFORM_FILE

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--event', required=True)
    parser.add_argument('--contract', type=Path, default=ROOT / 'contracts' / 'sales-orders.json')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    from google.cloud import bigquery
    project = os.environ['GOOGLE_CLOUD_PROJECT']
    client = bigquery.Client(project=project)
    dataform_dir = ROOT / 'dataform'
    transform = (dataform_dir / TRANSFORM_FILE).read_text(encoding='utf-8')
    validator = DataformSandboxValidator(dataform_dir, client, project)
    baseline = validator(transform)
    model = AdkModel()
    outcome = run_incident(json.loads(args.event), model, IncidentRegistry(),
                           json.loads(args.contract.read_text(encoding='utf-8')), transform,
                           BigQueryProfiler(client, f'{project}.bronze.orders_raw'), validator, baseline)
    outcome['baseline'] = baseline
    outcome['model_summary'] = model.summary
    args.output.write_text(json.dumps(outcome, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: outcome[k] for k in ('incident_id', 'decision', 'reason', 'tool_calls', 'proposals')},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
