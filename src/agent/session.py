"""Run one incident through a model with server-enforced tools."""
import re
import time

from src.agent.policy import INSTRUCTION, prompt_for
from src.agent.tools import GuardianTools, Limits, SessionClosed

_INCIDENT_ID = re.compile(r'^[a-z0-9-]{3,64}$')


def validate_event(event):
    if (not isinstance(event, dict) or not isinstance(event.get('incident_id'), str)
            or not _INCIDENT_ID.match(event['incident_id'])
            or event.get('batch_id') not in ('A', 'B', 'C')
            or not isinstance(event.get('stage'), str) or not isinstance(event.get('action'), str)
            or type(event.get('failed_rows')) is not int or event['failed_rows'] < 0):
        raise ValueError('Invalid incident event')
    return event


class IncidentRegistry:
    """In-memory stand-in for ops.incidents: one decision per incident_id."""

    def __init__(self):
        self.decisions = {}

    def get(self, incident_id):
        return self.decisions.get(incident_id)

    def record(self, outcome):
        self.decisions[outcome['incident_id']] = outcome


def run_incident(event, model, registry, contract, transform_text, profiler, validator, baseline,
                 limits=Limits(), clock=time.monotonic):
    event = validate_event(event)
    previous = registry.get(event['incident_id'])
    if previous is not None:
        return {**previous, 'decision': 'duplicate', 'previous_decision': previous['decision']}
    tools = GuardianTools(event, contract, transform_text, profiler, validator, baseline, limits, clock)
    started = clock()
    if event['stage'] != 'ASSERTION':
        try:
            tools.close('escalated', 'non-quality failure: verify the manifest or request a re-export')
        except SessionClosed:
            pass
    else:
        try:
            model.run(tools, INSTRUCTION, prompt_for(event))
        except SessionClosed:
            pass
        except Exception as exc:
            try:
                tools.close('escalated', f'model unavailable: {type(exc).__name__}')
            except SessionClosed:
                pass
        if tools.outcome is None:
            try:
                tools.close('escalated', 'model finished without a validated proposal')
            except SessionClosed:
                pass
    outcome = {**tools.outcome, 'model_id': getattr(model, 'model_id', None),
               'duration_seconds': round(clock() - started, 3), 'trace': tools.trace}
    registry.record(outcome)
    return outcome
