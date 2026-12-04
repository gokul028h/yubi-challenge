"""Offline evaluator showcase with persisted evidence and reviewer artifacts."""
import json
from pathlib import Path
import sys
from .audit import Monitor
from .extract import extract
from .fleet import cross_call, load_latest, summarize
from .report import render
from .store import ingest

ROOT = Path(__file__).resolve().parents[1]


def populate(db):
    for name, policy in [('calls.jsonl', ROOT/'policy.json'),
                         ('servicing.jsonl', ROOT/'policies/servicing.json')]:
        monitor = Monitor(policy)
        for line in (ROOT/'examples'/name).read_bytes().splitlines():
            with db:
                ingest(db, monitor, [line])
    monitor = Monitor(ROOT/'policies/servicing.json')
    for line in (ROOT/'examples/transcripts.jsonl').read_text(encoding='utf8').splitlines():
        with db:
            ingest(db, monitor, [json.dumps(extract(json.loads(line)))])
    # Intentionally out of arrival order: follow-up precedes opt-out export.
    # Offline fleet review orders by event time, then re-evaluates the snapshot.
    for key, hour, stop in [('follow-up', 16, False), ('opt-out', 9, True),
                            ('second-contact', 11, False), ('over-cap', 17, False),
                            ('outside-hours', 21, False)]:
        actions = ['start'] + (['stop_contact'] if stop else []) + ['end']
        trace = {'id': 'fleet-' + key, 'events': list(map(list, enumerate(actions))),
                 'context': {'borrower': 'synthetic-borrower-1', 'timezone': 'Asia/Kolkata',
                    'started_at': f'2026-12-01T{hour:02}:00:00+05:30',
                    'ended_at': f'2026-12-01T{hour:02}:01:00+05:30',
                    'agent': 'agent-v1', 'campaign': 'synthetic-demo', 'prompt': 'prompt-v1'}}
        with db:
            ingest(db, Monitor(), [json.dumps(trace)])


def write_report(db, destination='review.html'):
    rows = load_latest(db)
    contextual = [row for row in rows if isinstance((row.get('evidence') or {}).get('context'), dict)]
    cross_call(contextual)
    groups = summarize(rows)
    Path(destination).write_text(render(rows, groups), encoding='utf8')
    Path(destination).with_suffix('.json').write_text(json.dumps(groups, indent=2), encoding='utf8')
    print(json.dumps({'report': str(Path(destination).resolve()), 'unique_call_versions_or_unidentified_receipts': len(rows),
                      'cross_call_calls_with_findings': sum(bool(row.get('cross_call_findings')) for row in contextual),
                      'cross_call_scope': 'context-backed sample calls; offline snapshot'}), file=sys.stderr)
