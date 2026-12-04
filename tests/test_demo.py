import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
try:
    ZoneInfo('Asia/Kolkata')
    HAS_TZDATA = True
except ZoneInfoNotFoundError:
    HAS_TZDATA = False


class DemoTests(unittest.TestCase):
    @unittest.skipUnless(HAS_TZDATA, 'full demo requires system tzdata supplied by the pinned Docker image')
    def test_offline_evaluator_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, str(ROOT/'run.py'), '--demo'],
                                    cwd=tmp, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual(len(rows), 19)
            self.assertEqual([r['status'] for r in rows[:4]], ['pass', 'violation', 'violation', 'review'])
            summary = json.loads(result.stderr)
            self.assertEqual(summary['cross_call_calls_with_findings'], 4)
            page = (Path(tmp)/'review.html').read_text(encoding='utf8')
            self.assertIn('persistent_opt_out', page)
            self.assertIn('calling_hours', page)
            self.assertIn('daily_call_cap', page)
