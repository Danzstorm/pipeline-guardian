"""Google ADK adapter. Gemini drives the investigation; GuardianTools enforces every rule.

Vertex AI is selected with GOOGLE_GENAI_USE_VERTEXAI=TRUE, GOOGLE_CLOUD_PROJECT and
GOOGLE_CLOUD_LOCATION; credentials come from the runtime service account (ADC).
"""
import os

from src.agent.tools import SessionClosed


def _guarded(tools, call):
    try:
        return call()
    except SessionClosed as closed:
        return {'status': 'closed', 'decision': str(closed)}


def build_tools(tools):
    def get_failure() -> dict:
        """Return the confirmed failure of the incident under investigation."""
        return _guarded(tools, tools.get_failure)

    def profile_batch() -> dict:
        """Return key, JSON type and null counts per source_version for the incident batch, without rows."""
        return _guarded(tools, tools.profile_batch)

    def read_transform() -> dict:
        """Return the affected transform file and its current version-to-field amount mapping."""
        return _guarded(tools, tools.read_transform)

    def read_contract(version: int) -> dict:
        """Return the approved producer contract entry for a source_version."""
        return _guarded(tools, lambda: tools.read_contract(version))

    def validate_candidate(version: int, field: str) -> dict:
        """Add one contract-backed mapping (version -> JSON field, NUMERIC) and test batches A, B and C in the sandbox."""
        return _guarded(tools, lambda: tools.validate_candidate(version, field))

    def submit_proposal(candidate_hash: str) -> dict:
        """Open a human review proposal for the last validated candidate hash. Never publishes data."""
        return _guarded(tools, lambda: tools.submit_proposal(candidate_hash))

    def escalate(reason: str) -> dict:
        """Record why the incident cannot be fixed safely and keep the batch blocked."""
        return _guarded(tools, lambda: tools.escalate(reason))

    return [get_failure, profile_batch, read_transform, read_contract,
            validate_candidate, submit_proposal, escalate]


class AdkModel:
    def __init__(self, model_id=None):
        self.model_id = model_id or os.environ['MODEL_ID']
        self.summary = None

    def run(self, tools, instruction, prompt):
        from google.adk.agents import Agent
        from google.adk.runners import InMemoryRunner
        from google.genai import types

        agent = Agent(name='pipeline_guardian', model=self.model_id, instruction=instruction,
                      tools=build_tools(tools),
                      generate_content_config=types.GenerateContentConfig(temperature=0))
        runner = InMemoryRunner(agent=agent, app_name='pipeline_guardian')
        session = runner.session_service.create_session_sync(app_name='pipeline_guardian', user_id='ops')
        message = types.Content(role='user', parts=[types.Part(text=prompt)])
        for event in runner.run(user_id='ops', session_id=session.id, new_message=message):
            if event.is_final_response() and event.content and event.content.parts:
                self.summary = ''.join(part.text or '' for part in event.content.parts)
            if tools.outcome is not None:
                break
