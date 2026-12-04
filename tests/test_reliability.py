import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from src.audit import Monitor
from src.store import connect, ingest, MAX_LINE_BYTES

ROOT = Path(__file__).resolve().parents[1]


def wire(key, *actions):
    return json.dumps({'id': key, 'events': list(map(list, enumerate(('start', *actions, 'end'))))}).encode()


class ReliabilityTests(unittest.TestCase):
    def test_context_edits_are_conflicting_replays(self):
        db = connect(':memory:')
        first = json.loads(wire('context'))
        first['context'] = {'borrower': 'original'}
        changed = dict(first, context={'borrower': 'changed'})
        with db:
            results = ingest(db, Monitor(), map(json.dumps, [first, changed]))
        self.assertEqual(results[1]['status'], 'review')
        db.close()

    def test_review_identity_and_conflicts_are_durable(self):
        db = connect(':memory:')
        with db:
            first, unknown, conflict, repeat = ingest(db, Monitor(), [
                wire('x'), wire('unknown', 'disclose_balance', 'mystery'),
                wire('x', 'disclose_balance'), wire('x', 'disclose_balance')])
        self.assertEqual(first['status'], 'pass')
        self.assertEqual(unknown['id'], 'unknown')
        self.assertEqual(unknown['findings'][0]['seq'], 1)
        self.assertEqual(conflict['status'], 'review')
        self.assertEqual(repeat['status'], 'review')
        self.assertEqual(db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0], 4)
        self.assertEqual(db.execute("SELECT status FROM audits WHERE call='x'").fetchone()[0], 'review')
        self.assertEqual(db.execute('SELECT COUNT(*) FROM outbox WHERE delivered=0').fetchone()[0], 4)
        db.close()

    def test_binary_errors_and_oversized_line_do_not_stop_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = b'\n' + wire('before') + b'\n\xff\n' + wire('\ud800') + b'\n'
            data += b'x' * (MAX_LINE_BYTES * 2) + b'\n' + wire('after') + b'\n'
            result = subprocess.run([sys.executable, str(ROOT/'run.py'), '-'],
                                    input=data, cwd=tmp, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [json.loads(r) for r in result.stdout.splitlines()]
            self.assertEqual([r['status'] for r in rows], ['pass', 'review', 'review', 'review', 'pass'])
            self.assertEqual(rows[-1]['id'], 'after')

    def test_commit_before_output_can_be_recovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'audits.sqlite'
            db = connect(path)
            with db:
                expected = ingest(db, Monitor(), [wire('recover')])[0]
            db.close()  # Simulate process loss after commit, before output.
            command = [sys.executable, str(ROOT/'run.py'), '--drain-only', '--db', str(path)]
            recovered = subprocess.run(command, capture_output=True, text=True, timeout=20)
            self.assertEqual(json.loads(recovered.stdout)['attempt'], expected['attempt'])
            repeated = subprocess.run(command, capture_output=True, text=True, timeout=20)
            self.assertEqual(repeated.stdout, '')

    def test_locked_db_spools_and_returns_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'audits.sqlite'
            db = connect(path)
            db.execute('BEGIN IMMEDIATE')
            try:
                result = subprocess.run([sys.executable, str(ROOT/'run.py'), '-', '--retries', '0'],
                                        cwd=tmp, input=wire('blocked') + b'\n', capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 2)
                item = json.loads((Path(tmp)/'audit-retry.jsonl').read_text())
                self.assertEqual(bytes.fromhex(item['raw_hex']), wire('blocked') + b'\n')
                self.assertIn(b'retry_pending', result.stderr)
            finally:
                db.rollback()
                db.close()
            decoded = subprocess.run([sys.executable, '-m', 'src.retry', str(Path(tmp)/'audit-retry.jsonl')],
                                     cwd=ROOT, capture_output=True, timeout=15)
            self.assertEqual(decoded.returncode, 0, decoded.stderr)
            replay = subprocess.run([sys.executable, str(ROOT/'run.py'), '-'],
                                    cwd=tmp, input=decoded.stdout, capture_output=True, timeout=15)
            self.assertEqual(replay.returncode, 0, replay.stderr)
            self.assertEqual(json.loads(replay.stdout)['id'], 'blocked')

    def test_missing_file_has_structured_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, str(ROOT/'run.py'), 'missing.jsonl'],
                                    cwd=tmp, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stderr)['status'], 'error')
            self.assertNotIn('Traceback', result.stderr)

    def test_legacy_database_migrates_without_losing_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'legacy.sqlite'
            db = sqlite3.connect(path)
            db.execute('CREATE TABLE audits(call TEXT,policy TEXT,digest TEXT,findings TEXT, PRIMARY KEY(call,policy))')
            db.execute("INSERT INTO audits VALUES('old','p','d','[]')")
            db.commit()
            db.close()
            db = connect(path)
            self.assertEqual(db.execute('SELECT call,status FROM audits').fetchone(), ('old', 'review'))
            db.close()
