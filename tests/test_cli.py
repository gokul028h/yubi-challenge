import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def test_default_sample_from_unrelated_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, str(ROOT / 'run.py')],
                                    cwd=directory, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual([r['status'] for r in rows],
                             ['pass', 'violation', 'violation', 'review'])
            self.assertEqual(rows[1]['findings'][0]['seq'], 1)
            self.assertEqual(rows[2]['findings'][0]['seq'], 3)
            self.assertTrue((Path(directory) / 'audits.sqlite').exists())
