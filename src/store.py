import json
import sqlite3
from .audit import canonical


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def connect(path):
    db = sqlite3.connect(path, timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS audits (
        call TEXT, policy TEXT, digest TEXT, findings TEXT,
        PRIMARY KEY(call, policy))""")
    return db


def ingest(db, monitor, lines):
    """Caller owns the transaction. Emit results only after commit."""
    results = []
    for line in lines:
        try:
            call = json.loads(line, object_pairs_hook=unique_fields)
            key, digest, findings = monitor.check(call)
        except (ValueError, RecursionError) as error:
            results.append({"status": "review", "reason": str(error)})
            continue
        cursor = db.execute("INSERT OR IGNORE INTO audits VALUES(?,?,?,?)",
                            (key, monitor.version, digest, canonical(findings)))
        if cursor.rowcount == 0:
            old = db.execute("SELECT digest FROM audits WHERE call=? AND policy=?",
                             (key, monitor.version)).fetchone()[0]
            if old != digest:
                results.append({"id": key, "status": "review", "reason": "conflicting replay"})
                continue
        results.append({"id": key, "policy": monitor.version, "findings": findings,
                        "status": "violation" if findings else "pass"})
    return results

