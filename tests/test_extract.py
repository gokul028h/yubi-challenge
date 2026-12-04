import unittest
from pathlib import Path
from src.extract import extract, classify
from src.audit import Monitor


class ExtractionTests(unittest.TestCase):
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
