import copy
import json
import tempfile
import unittest
from pathlib import Path
from src.audit import Monitor


class ValidationTests(unittest.TestCase):
    def test_event_count_boundaries(self):
        monitor = Monitor()
        for count in (2, 2048):
            events = ['start'] + ['greeting']*(count-2) + ['end']
            self.assertEqual(monitor.check({'id': 'bound', 'events': list(map(list, enumerate(events)))})[2], [])
        with self.assertRaises(ValueError):
            monitor.check({'id': 'bound', 'events': [[i, 'greeting'] for i in range(2049)]})

    def test_hostile_ids_rejected(self):
        monitor = Monitor()
        for key in (' a', 'a ', ' ' * 10000 + 'x', '\ud800', 'a\n', ''):
            with self.subTest(key=repr(key)), self.assertRaises(ValueError):
                monitor.check({'id': key, 'events': [[0, 'start'], [1, 'end']]})

    def test_policy_mistakes_rejected(self):
        original = Monitor().policy
        cases = []
        p = copy.deepcopy(original)
        p['requires']['disclose_balnce'] = p['requires'].pop('disclose_balance')
        cases.append(p)
        p = copy.deepcopy(original)
        p['effects']['revoke_recording'][1] = 'false'
        cases.append(p)
        p = copy.deepcopy(original)
        p['requires']['disclose_balance'] = ['verifed']
        cases.append(p)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'policy.json'
            for p in cases:
                path.write_text(json.dumps(p), encoding='utf8')
                with self.assertRaises(ValueError):
                    Monitor(path)

    def test_duplicate_policy_fields_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'policy.json'
            path.write_text('{"events":[],"events":[]}', encoding='utf8')
            with self.assertRaises(ValueError):
                Monitor(path)
