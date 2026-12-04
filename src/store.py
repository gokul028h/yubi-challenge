"""Durable audit receipts, conservative replay snapshots and notification outbox."""
import hashlib
import json
import sqlite3
from .audit import canonical, unique_fields, valid_id

MAX_LINE_BYTES = 1024 * 1024


def connect(path, timeout=1.0):
    db = sqlite3.connect(path, timeout=timeout)
    try:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('BEGIN IMMEDIATE')
        db.execute('''CREATE TABLE IF NOT EXISTS audits (
            call TEXT, policy TEXT, digest TEXT, findings TEXT,
            PRIMARY KEY(call, policy))''')
        if 'status' not in {r[1] for r in db.execute('PRAGMA table_info(audits)')}:
            db.execute("ALTER TABLE audits ADD COLUMN status TEXT NOT NULL DEFAULT 'review'")
        db.execute('''CREATE TABLE IF NOT EXISTS attempts (
            attempt INTEGER PRIMARY KEY, call TEXT, policy TEXT NOT NULL,
            source_digest TEXT NOT NULL, result TEXT NOT NULL, evidence TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))''')
        db.execute('CREATE INDEX IF NOT EXISTS attempts_call ON attempts(call, policy)')
        db.execute('''CREATE TABLE IF NOT EXISTS outbox (
            attempt INTEGER PRIMARY KEY REFERENCES attempts(attempt),
            payload TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0)''')
        db.commit()
        return db
    except Exception:
        db.close()
        raise


def reject_constant(value):
    raise ValueError('non-finite JSON constant: ' + value)


def ingest(db, monitor, lines):
    """Caller owns transaction. Every receipt is retained, even invalid evidence."""
    results = []
    for line in lines:
        raw = line if isinstance(line, bytes) else line.encode('utf8', errors='surrogatepass')
        source_digest = hashlib.sha256(raw).hexdigest()
        key, evidence = None, None
        result = {'id': None, 'policy': monitor.version, 'findings': []}
        try:
            if len(raw) > MAX_LINE_BYTES:
                raise ValueError('line exceeds byte limit')
            call = json.loads(raw.decode('utf8'), object_pairs_hook=unique_fields,
                              parse_constant=reject_constant)
            if isinstance(call, dict):
                try:
                    key = valid_id(call.get('id'))
                except ValueError:
                    pass
            result['id'] = key
            evidence = canonical(call)
            key, digest, findings = monitor.check(call)
            result.update(id=key, findings=findings, status='violation' if findings else 'pass',
                          reason_code='evaluated')
            old = db.execute('SELECT digest,status FROM audits WHERE call=? AND policy=?',
                             (key, monitor.version)).fetchone()
            if old and (old[0] != digest or old[1] == 'review'):
                result.update(status='review', reason_code='conflicting_replay',
                              reason='conflicting replay; all versions retained')
            db.execute('''INSERT INTO audits(call,policy,digest,findings,status) VALUES(?,?,?,?,?)
                ON CONFLICT(call,policy) DO UPDATE SET digest=excluded.digest,
                findings=excluded.findings,status=excluded.status''',
                (key, monitor.version, digest, canonical(findings), result['status']))
        except (ValueError, UnicodeError, RecursionError) as error:
            result.update(status='review', reason_code='invalid_evidence', reason=str(error),
                          findings=getattr(error, 'findings', []))
            if key is not None:
                db.execute("UPDATE audits SET status='review' WHERE call=? AND policy=?", (key, monitor.version))
        result['source_digest'] = source_digest
        if len(raw) > MAX_LINE_BYTES:
            result['source_truncated'] = True
        cursor = db.execute('INSERT INTO attempts(call,policy,source_digest,result,evidence) VALUES(?,?,?,?,?)',
                            (key, monitor.version, source_digest, canonical(result), evidence))
        result['attempt'] = cursor.lastrowid
        db.execute('UPDATE attempts SET result=? WHERE attempt=?', (canonical(result), cursor.lastrowid))
        db.execute('INSERT INTO outbox(attempt,payload) VALUES(?,?)', (cursor.lastrowid, canonical(result)))
        results.append(result)
    return results
