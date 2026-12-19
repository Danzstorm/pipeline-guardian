import importlib.util
import unittest

from src.agent.tools import GuardianTools, Limits

EVENT = {'incident_id': 'sales-b-001', 'batch_id': 'B', 'stage': 'ASSERTION',
         'action': 'assert_amount_not_null', 'failed_rows': 2}
TRANSFORM = 'const MAPPING = {\n  1: "total_amount",\n};\n'


@unittest.skipIf(importlib.util.find_spec('google.adk') is None, 'google-adk not installed')
class AdkAdapterTests(unittest.TestCase):
    def test_registers_exactly_the_documented_tools(self):
        from src.agent.adk import build_tools
        tools = GuardianTools(EVENT, {'versions': {}}, TRANSFORM, None, None, {})
        self.assertEqual([f.__name__ for f in build_tools(tools)],
                         ['get_failure', 'profile_batch', 'read_transform', 'read_contract',
                          'validate_candidate', 'submit_proposal', 'escalate'])

    def test_closed_session_is_reported_to_the_model_not_raised(self):
        from src.agent.adk import build_tools
        tools = GuardianTools(EVENT, {'versions': {}}, TRANSFORM, None, None, {},
                              Limits(max_tool_calls=1))
        get_failure = build_tools(tools)[0]
        self.assertEqual(get_failure()['batch_id'], 'B')
        self.assertEqual(get_failure(), {'status': 'closed', 'decision': 'escalated'})
        self.assertEqual(tools.outcome['reason'], 'tool call budget exhausted')

    def test_agent_builds_with_model_id(self):
        from google.adk.agents import Agent
        from src.agent.adk import build_tools
        from src.agent.policy import INSTRUCTION
        tools = GuardianTools(EVENT, {'versions': {}}, TRANSFORM, None, None, {})
        agent = Agent(name='pipeline_guardian', model='gemini-test', instruction=INSTRUCTION,
                      tools=build_tools(tools))
        self.assertEqual(len(agent.tools), 7)


if __name__ == '__main__':
    unittest.main()
