"""Bounded binary JSONL ingestion, retry spool and at-least-once result output."""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from src.audit import Monitor
from src.store import MAX_LINE_BYTES, connect, ingest

ROOT = Path(__file__).resolve().parent


def records(stream):
    while True:
        raw = stream.readline(MAX_LINE_BYTES + 1)
        if not raw:
            return
        if len(raw) > MAX_LINE_BYTES and not raw.endswith(b'\n'):
            while True:
                remainder = stream.readline(MAX_LINE_BYTES + 1)
                if not remainder or remainder.endswith(b'\n'):
                    break
        if raw.strip():
            yield raw


def spool(path, raw, reason):
    envelope = {'reason': reason, 'sha256': hashlib.sha256(raw).hexdigest(),
                'raw_hex': raw.hex(), 'oversized_prefix': len(raw) > MAX_LINE_BYTES}
    with open(path, 'a', encoding='utf8') as stream:
        stream.write(json.dumps(envelope) + '\n')
        stream.flush()
        os.fsync(stream.fileno())


def drain(db):
    while True:
        pending = db.execute('SELECT attempt,payload FROM outbox WHERE delivered=0 ORDER BY attempt LIMIT 256').fetchall()
        if not pending:
            return
        for attempt, payload in pending:
            print(payload, flush=True)
            with db:
                db.execute('UPDATE outbox SET delivered=1 WHERE attempt=?', (attempt,))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', nargs='?', default=str(ROOT / 'examples/calls.jsonl'))
    parser.add_argument('--db', default='audits.sqlite')
    parser.add_argument('--spool', default='audit-retry.jsonl')
    parser.add_argument('--retries', type=int, default=3)
    parser.add_argument('--drain-only', action='store_true')
    parser.add_argument('--policy', default=str(ROOT/'policy.json'))
    parser.add_argument('--demo', action='store_true')
    args = parser.parse_args()
    if not 0 <= args.retries <= 10:
        parser.error('--retries must be between 0 and 10')
    db, stream = None, None
    failed = False
    try:
        monitor = Monitor(args.policy)
        if args.demo:
            from src.demo import populate, write_report
            db = connect(args.db)
            populate(db)
            drain(db)
            write_report(db)
            return 0
        if args.drain_only:
            db = connect(args.db)
            drain(db)
            return 0
        stream = sys.stdin.buffer if args.source == '-' else open(args.source, 'rb')
        for line_number, raw in enumerate(records(stream), 1):
            for retry in range(args.retries + 1):
                try:
                    if db is None:
                        db = connect(args.db)
                    with db:
                        ingest(db, monitor, [raw])
                    drain(db)
                    break
                except sqlite3.OperationalError as error:
                    if retry < args.retries and ('locked' in str(error) or 'busy' in str(error)):
                        time.sleep(0.05 * 2 ** retry)
                        continue
                    spool(args.spool, raw, str(error))
                    print(json.dumps({'status': 'retry_pending', 'line': line_number,
                                      'reason_code': 'storage_unavailable', 'spool': args.spool}), file=sys.stderr)
                    failed = True
                    break
        return 2 if failed else 0
    except (OSError, ValueError, sqlite3.Error) as error:
        print(json.dumps({'status': 'error', 'reason': str(error)}), file=sys.stderr)
        return 2
    finally:
        if db is not None:
            db.close()
        if stream is not None and stream is not sys.stdin.buffer:
            stream.close()


if __name__ == '__main__':
    sys.exit(main())
