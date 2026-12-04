import itertools
from pathlib import Path
import unittest
from src.audit import Monitor
from src.temporal import Guard, Session

POLICY = Path(__file__).resolve().parents[1]/'policies/servicing.json'


def findings(*actions):
    m = Monitor(POLICY)
    return m.check({'id': 'test', 'events': list(map(list, enumerate(actions)))})[2]


class TemporalTests(unittest.TestCase):
    def test_dropped_call_waiver_and_late_drop(self):
        self.assertEqual(findings('start', 'drop'), [])
        self.assertTrue(findings('start', 'greeting', 'smalltalk', 'drop'))
        self.assertEqual(findings('start', 'ai_disclosure', 'transfer'), [])

    def test_third_party_invalidates_identity_and_prohibitions(self):
        result = findings('start', 'ai_disclosure', 'recording_notice', 'verify',
                          'third_party_detected', 'disclose_balance', 'threat', 'end')
        self.assertEqual([f.get('missing') for f in result if 'missing' in f],
                         ['verified', 'not_third_party'])
        self.assertIn('forbidden:threat', [f.get('rule') for f in result])

    def test_response_at_exact_deadline_and_end(self):
        prefix = ('start', 'ai_disclosure', 'recording_notice', 'caller_requests_stop')
        self.assertEqual(findings(*prefix, 'greeting', 'stop_contact', 'end'), [])
        self.assertIn('acknowledge_stop', [f.get('rule') for f in findings(*prefix, 'greeting', 'greeting', 'stop_contact', 'end')])
        self.assertIn('acknowledge_stop', [f.get('rule') for f in findings(*prefix, 'end')])

    def test_guard_denial_does_not_grant_state(self):
        guard = Guard(Monitor())
        self.assertFalse(guard.allow('disclose_balance')['allowed'])
        self.assertFalse(guard.allow('start_recording')['allowed'])
        self.assertEqual(guard.session.position, 0)
        guard.observe('verify')
        self.assertTrue(guard.allow('disclose_balance')['allowed'])
        with self.assertRaises(ValueError):
            guard.observe('start')

    def test_recording_stop_deadline(self):
        prefix = ('start', 'ai_disclosure', 'recording_notice', 'opt_in_recording',
                  'start_recording', 'revoke_recording')
        self.assertEqual(findings(*prefix, 'stop_recording', 'end'), [])
        self.assertIn('stop_recording_after_revocation', [f.get('rule') for f in findings(*prefix, 'greeting', 'end')])
        self.assertEqual(findings('start', 'ai_disclosure', 'recording_notice', 'revoke_recording', 'end'), [])

    def test_payment_count_limit(self):
        result = findings('start', 'ai_disclosure', 'recording_notice', 'verify',
                          'request_payment', 'request_payment', 'request_payment', 'end')
        self.assertEqual([f['rule'] for f in result], ['limit:request_payment'])

    def test_response_monitor_against_independent_bounded_oracle(self):
        policy = Monitor().policy
        policy['events'] += ['trigger', 'response', 'neutral']
        policy['responses'] = [{'name': 'r', 'trigger': 'trigger', 'response': 'response', 'within': 2}]
        for size in range(6):
            for actions in itertools.product(('trigger', 'response', 'neutral'), repeat=size):
                events = ['start', *actions, 'end']
                expected = [i for i, e in enumerate(events) if e == 'trigger' and
                            'response' not in events[i+1:i+3]]
                session = Session(policy)
                for event in events:
                    session.observe(event)
                self.assertEqual([f['seq'] for f in session.findings], expected)
