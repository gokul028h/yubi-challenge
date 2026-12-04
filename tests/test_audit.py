import itertools
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from src.audit import Monitor
from src.store import connect, ingest


def trace(*actions):
    return {"id": "case", "events": [list(e) for e in enumerate(("start", *actions, "end"))]}


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.monitor = Monitor()

    def test_exhaustive_identity_histories(self):
        for length in range(6):
            for actions in itertools.product(("verify", "invalidate_identity", "disclose_balance"), repeat=length):
                # Independent oracle reads the most recent identity transition backwards.
                expected = []
                for pos, action in enumerate(actions):
                    previous = next((v for v in reversed(actions[:pos]) if v != "disclose_balance"), None)
                    if action == "disclose_balance" and previous != "verify":
                        expected.append(pos+1)
                call = trace(*actions)
                call["events"].reverse()
                self.assertEqual([f["seq"] for f in self.monitor.check(call)[2]], expected)

    def test_revocation_and_opt_out(self):
        call = trace("verify", "opt_in_recording", "start_recording", "revoke_recording",
                     "start_recording", "stop_contact", "request_payment")
        self.assertEqual([f["missing"] for f in self.monitor.check(call)[2]], ["consent","contact_allowed"])

    def test_bad_evidence(self):
        for events in ([[0,"start"],[2,"end"]], [[0,"start"],[0,"end"]],
                       [[False,"start"],[1,"end"]], [[0,"start"],[1,"mystery"],[2,"end"]],
                       [[0,"start"],[1,"end"],[2,"end"]]):
            with self.assertRaises(ValueError):
                self.monitor.check({"id":"x","events":events})

    def test_concurrent_retry_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite"
            db = connect(path)
            def write(call):
                writer = connect(path)
                try:
                    with writer:
                        return ingest(writer,self.monitor,[json.dumps(call)])[0]
                finally:
                    writer.close()
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(write,[trace("disclose_balance")]*12))
            self.assertTrue(all(r["status"] == "violation" for r in results))
            self.assertEqual(write(trace("verify"))["status"],"review")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM audits").fetchone()[0],1)
            db.close()


    def test_ambiguous_fields_require_review(self):
        db = connect(":memory:")
        line = '{"id":"x","events":[[0,"start"],[1,"disclose_balance"],[2,"end"]],"events":[[0,"start"],[1,"end"]]}'
        self.assertEqual(ingest(db,self.monitor,[line])[0]["status"],"review")
        db.close()
