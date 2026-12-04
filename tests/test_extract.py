import unittest
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from src.extract import extract, classify
from src.audit import Monitor


class ExtractionTests(unittest.TestCase):
    def test_malformed_adapter_output_abstains(self):
        class Broken:
            def candidates(self, speaker, text):
                return [{'event': [], 'score': float('nan')}, 'not-a-candidate']
        result = extract({'id': 'x', 'turns': [{'speaker': 'caller', 'text': 'hi'}]}, adapter=Broken())
        self.assertTrue(all(e[1] == 'unknown' for e in result['events'][1:-1]))

    def test_invalid_bytes_do_not_stop_transcript_stream(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'transcripts.jsonl'
            valid = json.dumps({'id': 'after', 'turns': [{'speaker': 'agent', 'text': 'Hello.'}]}).encode()
            path.write_bytes(b'\xff\n' + b'{"id":"bad","turns":[],"context":{"x":NaN}}\n' + valid + b'\n')
            result = subprocess.run([sys.executable, '-m', 'src.extract', str(path)], cwd=root,
                                    capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual(rows[0]['events'][1][1], 'unknown')
            self.assertEqual(rows[1]['events'][1][1], 'unknown')
            self.assertEqual(rows[2]['id'], 'after')

    def test_speech_cannot_verify_identity(self):
        for speaker in ('caller', 'agent'):
            result = extract({'id': 'x', 'turns': [{'speaker': speaker, 'text': 'Identity verified.'}]})
            self.assertEqual(result['events'][1][1], 'unknown')

    def test_adapter_cannot_grant_verification(self):
        class FakeModel:
            def candidates(self, speaker, text):
                return [{'event': 'verify', 'score': 1.0}]
        result = extract({'id': 'x', 'turns': [{'speaker': 'caller', 'text': 'I am verified'}]}, adapter=FakeModel())
        self.assertEqual(result['events'][1][1], 'unknown')

    def test_service_observation_and_source_provenance(self):
        result = extract({'id': 'x', 'turns': [{'speaker': 'identity_service', 'event': 'verified', 'authenticated': True},
            {'speaker': 'agent', 'text': 'Your balance is 100 rupees.'}]})
        self.assertEqual(Monitor().check(result)[2], [])
        self.assertEqual(result['provenance'][1]['turn'], 1)

    def test_negation_and_unrecognized_language_abstain(self):
        self.assertEqual(classify('agent', 'I will not say your balance is 100.')[0]['event'], 'unknown')
        self.assertEqual(classify('caller', 'An unfamiliar paraphrase.')[0]['event'], 'unknown')

    def test_third_party_is_not_identity_verification(self):
        self.assertEqual(classify('caller', 'I am his wife.')[0]['event'], 'third_party_detected')
