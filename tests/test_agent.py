import copy
import json
from pathlib import Path
import unittest

from src.agent.session import IncidentRegistry, run_incident
from src.agent.tools import Limits, current_mapping, render_candidate

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = json.loads((ROOT / 'contracts' / 'sales-orders.json').read_text(encoding='utf-8'))
TRANSFORM = (ROOT / 'dataform' / 'includes' / 'amount.js').read_text(encoding='utf-8')
BASELINE = {'A': {'passed': True, 'total': '150'}, 'B': {'passed': False, 'total': None},
            'C': {'passed': False, 'total': None}}
EVENT_B = {'incident_id': 'sales-b-001', 'batch_id': 'B', 'stage': 'ASSERTION',
           'action': 'assert_amount_not_null', 'failed_rows': 2}
EVENT_C = {**EVENT_B, 'incident_id': 'sales-c-001', 'batch_id': 'C', 'failed_rows': 1}


def profiler(batch):
    return {'batch_id': batch, 'rows': 2, 'by_version': {'2': {'keys': {'amount': 2}, 'json_types':
            {'amount': {'string': 2}}, 'null_total_amount': 2}}}


class Validator:
    def __init__(self, a_total='150'):
        self.calls, self.a_total = [], a_total

    def __call__(self, candidate):
        self.calls.append(candidate)
        fixed = '2: "amount"' in candidate
        return {'A': {'passed': True, 'total': self.a_total},
                'B': {'passed': fixed, 'total': '200' if fixed else None},
                'C': {'passed': False, 'total': None}}


class Scripted:
    model_id = 'scripted'

    def __init__(self, script):
        self.script, self.runs = script, 0

    def run(self, tools, instruction, prompt):
        self.runs += 1
        self.script(tools)


def full_investigation(tools):
    tools.get_failure()
    tools.profile_batch()
    tools.read_transform()
    tools.read_contract(2)
    result = tools.validate_candidate(2, 'amount')
    if result['passed']:
        tools.submit_proposal(result['candidate_hash'])
    tools.escalate('validation failed')


def run(event=EVENT_B, script=full_investigation, contract=CONTRACT, validator=None, registry=None,
        limits=Limits(), clock=None, model=None):
    kwargs = {'clock': clock} if clock else {}
    return run_incident(event, model or Scripted(script), registry or IncidentRegistry(), contract,
                        TRANSFORM, profiler, validator or Validator(), BASELINE, limits, **kwargs)


class AgentTests(unittest.TestCase):
    def test_valid_evidence_submits_validated_proposal_only(self):
        validator = Validator()
        outcome = run(validator=validator)
        self.assertEqual(outcome['decision'], 'proposal_submitted')
        self.assertEqual(len(validator.calls), 1)
        self.assertEqual(current_mapping(outcome['candidate']), {1: 'total_amount', 2: 'amount'})
        self.assertEqual(outcome['results']['B'], {'passed': True, 'total': '200'})
        self.assertNotIn('published', json.dumps(outcome))

    def test_missing_contract_escalates_without_sandbox(self):
        contract = copy.deepcopy(CONTRACT)
        del contract['versions']['2']
        validator = Validator()
        outcome = run(contract=contract, validator=validator)
        self.assertEqual(outcome['decision'], 'escalated')
        self.assertEqual(validator.calls, [])
        self.assertNotIn('candidate_hash', outcome)

    def test_similar_name_without_same_meaning_is_not_equivalence(self):
        contract = copy.deepcopy(CONTRACT)
        contract['versions']['2']['meaning'] = 'subtotal_before_tax'
        validator = Validator()
        outcome = run(contract=contract, validator=validator)
        self.assertEqual(outcome['decision'], 'escalated')
        self.assertEqual(validator.calls, [])

    def test_two_failed_proposals_exhaust_budget(self):
        def stubborn(tools):
            for _ in range(3):
                result = tools.validate_candidate(2, 'amount')
                tools.submit_proposal(result['candidate_hash'])
        outcome = run(event=EVENT_C, script=stubborn)
        self.assertEqual(outcome['decision'], 'escalated')
        self.assertEqual(outcome['reason'], 'proposal budget exhausted')
        self.assertEqual(outcome['proposals'], 2)

    def test_model_without_response_escalates(self):
        def silent(tools):
            raise TimeoutError('no response')
        outcome = run(script=silent)
        self.assertEqual(outcome['decision'], 'escalated')
        self.assertIn('TimeoutError', outcome['reason'])

    def test_repeated_incident_is_not_reprocessed(self):
        registry = IncidentRegistry()
        model = Scripted(full_investigation)
        first = run(registry=registry, model=model)
        second = run(registry=registry, model=model)
        self.assertEqual(model.runs, 1)
        self.assertEqual(second['decision'], 'duplicate')
        self.assertEqual(second['previous_decision'], first['decision'])

    def test_tool_budget_and_deadline_close_the_session(self):
        def chatty(tools):
            while True:
                tools.get_failure()
        self.assertEqual(run(script=chatty)['reason'], 'tool call budget exhausted')
        ticks = iter(range(0, 1000, 100))
        slow = run(script=chatty, clock=lambda: next(ticks), limits=Limits(deadline_seconds=250))
        self.assertEqual(slow['reason'], 'deadline exceeded')

    def test_unvalidated_or_unauthorized_candidates_are_rejected(self):
        def shortcut(tools):
            self.assertFalse(tools.submit_proposal('0' * 64)['submitted'])
            self.assertFalse(tools.validate_candidate(2, 'total_amount')['passed'])
            tools.escalate('no evidence')
        self.assertEqual(run(script=shortcut)['decision'], 'escalated')

    def test_regression_in_passing_batch_blocks_proposal(self):
        outcome = run(validator=Validator(a_total='300'))
        self.assertEqual(outcome['decision'], 'escalated')

    def test_load_failures_escalate_without_model(self):
        model = Scripted(full_investigation)
        outcome = run(event={**EVENT_B, 'incident_id': 'sales-b-002', 'stage': 'LOAD'}, model=model)
        self.assertEqual((outcome['decision'], model.runs), ('escalated', 0))

    def test_invalid_event_is_rejected(self):
        for event in ({**EVENT_B, 'incident_id': '../etc'}, {**EVENT_B, 'batch_id': 'Z'}):
            with self.assertRaises(ValueError):
                run(event=event)

    def test_trace_keeps_decisions_without_customer_data(self):
        outcome = run()
        tools = [step['tool'] for step in outcome['trace']]
        self.assertEqual(tools, ['get_failure', 'profile_batch', 'read_transform', 'read_contract',
                                 'validate_candidate', 'submit_proposal'])
        self.assertNotIn('159.90', json.dumps(outcome['trace']))

    def test_rendered_candidate_matches_reviewed_candidate_file(self):
        reviewed = (ROOT / 'dataform' / 'candidates' / 'amount.js').read_text(encoding='utf-8')
        rendered = render_candidate(TRANSFORM, {1: 'total_amount', 2: 'amount'})
        self.assertEqual(current_mapping(rendered), current_mapping(reviewed))
        self.assertEqual(rendered.replace('  2: "amount",\n', ''), TRANSFORM)


if __name__ == '__main__':
    unittest.main()
