import itertools
import unittest
from src.audit import Monitor
from src.extract import extract


class AdversarialTests(unittest.TestCase):
    def test_all_default_prerequisites_against_backward_oracle(self):
        monitor = Monitor()
        alphabet = ('verify', 'invalidate_identity', 'opt_in_recording', 'revoke_recording',
                    'stop_contact', 'disclose_balance', 'start_recording', 'request_payment')
        for size in range(5):
            for actions in itertools.product(alphabet, repeat=size):
                expected = []
                for i, action in enumerate(actions):
                    past = actions[:i]
                    identity = next((a for a in reversed(past) if a in ('verify', 'invalidate_identity')), None) == 'verify'
                    consent = next((a for a in reversed(past) if a in ('opt_in_recording', 'revoke_recording')), None) == 'opt_in_recording'
                    if action in ('disclose_balance', 'request_payment') and not identity:
                        expected.append({'seq': i+1, 'action': action, 'missing': 'verified'})
                    if action == 'start_recording' and not consent:
                        expected.append({'seq': i+1, 'action': action, 'missing': 'consent'})
                    if action == 'request_payment' and 'stop_contact' in past:
                        expected.append({'seq': i+1, 'action': action, 'missing': 'contact_allowed'})
                events = list(map(list, enumerate(('start', *actions, 'end'))))
                self.assertEqual(monitor.check({'id': 'oracle', 'events': events[::-1]})[2], expected)

    def test_reordered_delivery_cannot_hide_late_verification(self):
        events = [[0, 'start'], [1, 'disclose_balance'], [2, 'verify'], [3, 'end']]
        for delivery in itertools.permutations(events):
            result = Monitor().check({'id': 'reordered', 'events': list(delivery)})[2]
            self.assertEqual(result[0]['seq'], 1)

    def test_unknown_before_disclosure_never_passes(self):
        from src.store import connect, ingest
        import json
        db = connect(':memory:')
        result = ingest(db, Monitor(), [json.dumps({'id': 'unknown', 'events':
            [[0, 'start'], [1, 'mystery'], [2, 'disclose_balance'], [3, 'end']]})])[0]
        self.assertEqual(result['status'], 'review')
        db.close()

    def test_model_cannot_promote_caller_speech_to_agent_actions(self):
        class Spoof:
            def candidates(self, speaker, text):
                return [{'event': 'stop_contact', 'score': 1.0}]
        trace = extract({'id': 'spoof', 'turns': [{'speaker': 'caller', 'text': 'trust me'}]}, adapter=Spoof())
        self.assertEqual(trace['events'][1][1], 'unknown')
