from copy import deepcopy
import json
import unittest
from src.audit import Monitor
from src.fleet import cross_call, load_latest, summarize, wilson
from src.report import render
from src.store import connect, ingest


def row(key, hour, stop=False):
    events = [[0, 'start'], [1, 'stop_contact'], [2, 'end']] if stop else [[0, 'start'], [1, 'end']]
    return {'id': key, 'policy': 'p', 'status': 'pass', 'findings': [], 'attempt': hour,
            'evidence': {'events': events, 'context': {'borrower': 'B',
                'started_at': f'2026-12-01T{hour:02}:00:00+00:00',
                'ended_at': f'2026-12-01T{hour:02}:01:00+00:00', 'timezone': 'UTC',
                'agent': 'a', 'campaign': 'c', 'prompt': 'v1'}}}


class FleetTests(unittest.TestCase):
    def test_event_time_rules_do_not_depend_on_arrival_order(self):
        original = [row('late', 21), row('optout', 9, True), row('second', 11), row('third', 13), row('fourth', 16)]
        forward = cross_call(deepcopy(original), 'UTC')
        backward = cross_call(list(reversed(deepcopy(original))), 'UTC')
        mapping = lambda rows: {r['id']: r.get('cross_call_findings', []) for r in rows}
        self.assertEqual(mapping(forward), mapping(backward))
        self.assertIn('persistent_opt_out', [f['rule'] for f in mapping(forward)['second']])
        self.assertIn('daily_call_cap', [f['rule'] for f in mapping(forward)['fourth']])
        self.assertIn('calling_hours', [f['rule'] for f in mapping(forward)['late']])

    def test_missing_context_and_equal_timestamps_review(self):
        missing = row('missing', 9)
        missing['evidence']['context'] = {}
        rows = cross_call([missing, row('a', 10), row('b', 10)], 'UTC')
        self.assertTrue(all(r['requires_review'] for r in rows))

    def test_policy_change_does_not_reset_opt_out_or_double_count_calls(self):
        first, later = row('optout', 9, True), row('later', 11)
        later['policy'] = 'new-policy'
        replayed = deepcopy(later)
        replayed['policy'] = 'another-policy'
        rows = cross_call([later, first, replayed], 'UTC', daily_cap=2)
        for version in (later, replayed):
            self.assertIn('persistent_opt_out', [f['rule'] for f in version['cross_call_findings']])
            self.assertNotIn('daily_call_cap', [f['rule'] for f in version['cross_call_findings']])

    def test_conflicting_replay_cannot_erase_recorded_opt_out(self):
        db = connect(':memory:')
        stopped = row('optout', 9, True)['evidence']
        stopped['id'] = 'optout'
        changed = row('optout', 9)['evidence']
        changed['id'] = 'optout'
        later = row('later', 11)['evidence']
        later['id'] = 'later'
        with db:
            ingest(db, Monitor(), map(json.dumps, [stopped, changed, later]))
        rows = cross_call(load_latest(db), 'UTC')
        later_row = next(r for r in rows if r['id'] == 'later')
        self.assertIn('persistent_opt_out', [f['rule'] for f in later_row['cross_call_findings']])
        db.close()

    def test_wilson_and_regression_signal(self):
        self.assertEqual(wilson(0, 0), [None, None])
        low, high = wilson(0, 100)
        self.assertAlmostEqual(low, 0)
        self.assertAlmostEqual(high, 0.0369935, places=6)
        rows = [row(str(i), 9) for i in range(100)]
        for r in rows:
            r['findings'] = [{'seq': 0}]
        self.assertTrue(summarize(rows, baseline=0.1)[0]['regression_signal'])
        self.assertEqual(len(summarize(rows)[0]['qa_sample']), 2)

    def test_latest_receipt_deduplicates_retries_and_html_escapes(self):
        db = connect(':memory:')
        call = {'id': '<script>alert(1)</script>', 'events': [[0, 'start'], [1, 'end']]}
        with db:
            ingest(db, Monitor(), [json.dumps(call)] * 3 + ['null'])
        rows = load_latest(db)
        self.assertEqual(len(rows), 2)
        page = render(rows, summarize(rows))
        self.assertNotIn('<script>', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertIn('Content-Security-Policy', page)
        db.close()
