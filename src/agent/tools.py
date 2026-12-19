"""Server-side tools for one authorized incident. The model never chooses resources.

Every limit lives here, not in the prompt: tool budget, proposal budget, deadline,
contract equivalence and validated-hash submission. No tool can publish data.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import time

TRANSFORM_FILE = 'includes/amount.js'
_MAPPING_BLOCK = re.compile(r'const MAPPING = \{\n(?:  \d+: "[a-z_]+",\n)*\};')


class SessionClosed(Exception):
    """Raised once the session has a final decision or exhausted a limit."""


@dataclass(frozen=True)
class Limits:
    max_tool_calls: int = 10
    max_proposals: int = 2
    deadline_seconds: float = 300


def current_mapping(transform_text):
    block = _MAPPING_BLOCK.search(transform_text)
    if block is None:
        raise ValueError('Amount mapping block not found')
    return {int(v): k for v, k in re.findall(r'(\d+): "([a-z_]+)"', block.group())}


def render_candidate(transform_text, mapping):
    """Rewrite only the mapping block of the fixed template."""
    entries = ''.join(f'  {version}: "{field}",\n' for version, field in sorted(mapping.items()))
    rendered, count = _MAPPING_BLOCK.subn(f'const MAPPING = {{\n{entries}}};', transform_text)
    if count != 1:
        raise ValueError('Amount mapping block not found')
    return rendered


def sha256(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


class GuardianTools:
    def __init__(self, event, contract, transform_text, profiler, validator, baseline,
                 limits=Limits(), clock=time.monotonic):
        self.event, self.contract, self.transform_text = event, contract, transform_text
        self.profiler, self.validator, self.baseline = profiler, validator, baseline
        self.limits, self.clock = limits, clock
        self.started = clock()
        self.trace, self.calls, self.proposals = [], 0, 0
        self.validated = None
        self.outcome = None
        self.contract_ref = sha256(json.dumps(contract, sort_keys=True))

    def _enter(self, tool, **args):
        if self.outcome is not None:
            raise SessionClosed(self.outcome['decision'])
        self.calls += 1
        self.trace.append({'tool': tool, 'args': args, 'status': 'called'})
        if self.calls > self.limits.max_tool_calls:
            self.close('escalated', 'tool call budget exhausted')
        if self.clock() - self.started > self.limits.deadline_seconds:
            self.close('escalated', 'deadline exceeded')

    def _result(self, status):
        self.trace[-1]['status'] = status

    def close(self, decision, reason, **details):
        if self.outcome is None:
            self.outcome = {'incident_id': self.event['incident_id'], 'batch_id': self.event['batch_id'],
                            'decision': decision, 'reason': reason, 'contract_ref': self.contract_ref,
                            'tool_calls': self.calls, 'proposals': self.proposals, **details}
        raise SessionClosed(decision)

    def get_failure(self):
        """Return the confirmed failure of the incident under investigation."""
        self._enter('get_failure')
        self._result('ok')
        return {k: self.event[k] for k in ('incident_id', 'batch_id', 'stage', 'action', 'failed_rows')}

    def profile_batch(self):
        """Return key, type and null counts per source_version for the incident batch, without rows."""
        self._enter('profile_batch')
        profile = self.profiler(self.event['batch_id'])
        self._result('ok')
        return profile

    def read_transform(self):
        """Return the affected transform file and its current amount mapping."""
        self._enter('read_transform')
        self._result('ok')
        return {'file': TRANSFORM_FILE, 'sha256': sha256(self.transform_text),
                'mapping': {str(v): k for v, k in current_mapping(self.transform_text).items()},
                'content': self.transform_text}

    def read_contract(self, version: int):
        """Return the approved producer contract entry for a source_version."""
        self._enter('read_contract', version=version)
        entry = self.contract.get('versions', {}).get(str(version))
        self._result('found' if entry else 'missing')
        if entry is None:
            return {'found': False, 'version': version, 'contract_ref': self.contract_ref}
        return {'found': True, 'version': version, 'contract_ref': self.contract_ref, **entry}

    def validate_candidate(self, version: int, field: str):
        """Add one contract-backed mapping and test A, B and C in the sandbox."""
        self._enter('validate_candidate', version=version, field=field)
        if self.proposals >= self.limits.max_proposals:
            self.close('escalated', 'proposal budget exhausted')
        self.proposals += 1
        mapping = current_mapping(self.transform_text)
        versions = self.contract.get('versions', {})
        entry = versions.get(str(version))
        rejection = None
        if type(version) is not int or entry is None:
            rejection = 'no approved contract for this version'
        elif version in mapping:
            rejection = 'version already mapped'
        elif field != entry.get('field'):
            rejection = 'field not authorized by the contract'
        elif entry.get('meaning') not in {versions.get(str(v), {}).get('meaning') for v in mapping}:
            rejection = 'contract does not prove equivalence with the mapped versions'
        if rejection:
            self._result('rejected')
            return {'passed': False, 'reason': rejection}
        candidate = render_candidate(self.transform_text, {**mapping, version: field})
        results = self.validator(candidate)
        batch = self.event['batch_id']
        regressions = [b for b, r in self.baseline.items()
                       if r['passed'] and results.get(b) != r]
        passed = bool(results.get(batch, {}).get('passed')) and not regressions
        self._result('passed' if passed else 'failed')
        if passed:
            self.validated = {'hash': sha256(candidate), 'content': candidate, 'results': results}
        return {'passed': passed, 'candidate_hash': sha256(candidate), 'results': results,
                'regressions': regressions}

    def submit_proposal(self, candidate_hash: str):
        """Open a review proposal for the last validated candidate. Never publishes data."""
        self._enter('submit_proposal', candidate_hash=candidate_hash)
        if self.validated is None or candidate_hash != self.validated['hash']:
            self._result('rejected')
            return {'submitted': False, 'reason': 'only the last validated candidate can be proposed'}
        self._result('accepted')
        self.close('proposal_submitted', 'validated candidate awaiting human review',
                   candidate_hash=candidate_hash, file=TRANSFORM_FILE,
                   candidate=self.validated['content'], results=self.validated['results'])

    def escalate(self, reason: str):
        """Record the reason and keep the batch blocked."""
        self._enter('escalate')
        self._result('ok')
        self.close('escalated', str(reason)[:500])
