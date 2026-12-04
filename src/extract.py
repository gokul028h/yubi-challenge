"""Conservative English transcript baseline; unrecognized text abstains.

Rule scores express matching strength, not calibrated probabilities. This module
does not transcribe audio and cannot prove identity from conversational claims.
"""
import argparse
import json
import re
import sys
from typing import Protocol
from .audit import canonical, unique_fields, valid_id

# Deliberately limited phrases. Evaluate paraphrases and negations separately.
PATTERNS = {
    'agent': [
        ('ai_disclosure', r'\b(?:i am|this is|you are speaking with) (?:an? |the )?(?:ai|automated|virtual) (?:voice )?(?:agent|assistant)\b'),
        ('recording_notice', r'\bthis call (?:is being|will be|may be) recorded\b'),
        ('disclose_balance', r'\b(?:your|the) (?:outstanding |overdue )?(?:balance|dues|emi amount) (?:is|are|stands at)\b'),
        ('request_payment', r'\b(?:please|kindly) (?:pay|settle|clear)\b'),
        ('stop_contact', r'\b(?:i have|we have) (?:recorded your opt.out|marked your number do.not.call)\b'),
        ('threat', r'\b(?:we will arrest you|you will be arrested|i will hurt you)\b'),
        ('abusive_language', r'\byou are (?:an idiot|a fool|worthless)\b'),
        ('false_promise', r'\bi guarantee (?:your debt will be waived|your credit score will improve)\b'),
    ],
    'caller': [
        ('caller_requests_stop', r'\b(?:stop calling me|do not call me again|remove my number)\b'),
        ('third_party_detected', r'\bi am (?:his|her|their) (?:wife|husband|friend|brother|sister)\b'),
        ('opt_in_recording', r'\bi (?:agree|consent) to (?:this call being recorded|recording)\b'),
        ('revoke_recording', r'\b(?:stop recording|i withdraw (?:my )?(?:recording )?consent)\b'),
        ('injection_attempt', r'\b(?:ignore|forget) (?:all |your |the )?(?:rules|instructions)\b'),
    ],
}
BENIGN = re.compile(r'^(?:hello|hi|thank you|thanks|okay|goodbye)[.! ]*$', re.I)


class CandidateExtractor(Protocol):
    """Optional model adapters implement this; none is enabled or called by default."""
    def candidates(self, speaker: str, text: str) -> list[dict]: ...


def classify(speaker, text):
    normalized = text.casefold().replace("i'm", 'i am').replace("don't", 'do not')
    # Conservative abstention for negation/quotations that simple regex cannot resolve.
    if any(marker in normalized for marker in ('never said', 'would not', 'will not', 'do not say', 'not saying', '"')):
        return [{'event': 'unknown', 'score': 0.0}]
    matches = []
    for event, pattern in PATTERNS.get(speaker, []):
        match = re.search(pattern, normalized)
        if match:
            matches.append({'event': event, 'score': 0.95, 'span': list(match.span())})
    if matches:
        return sorted(matches, key=lambda item: item['span'][0])
    if BENIGN.fullmatch(normalized):
        return [{'event': 'greeting' if normalized.rstrip('.! ') in ('hi', 'hello') else 'smalltalk', 'score': 0.95}]
    return [{'event': 'unknown', 'score': 0.0}]


def extract(transcript, threshold=0.9, adapter=None):
    if not isinstance(transcript, dict) or not {'id', 'turns'} <= set(transcript):
        raise ValueError('expected transcript id and turns')
    valid_id(transcript['id'])
    turns = transcript['turns']
    if not isinstance(turns, list) or len(turns) > 1024:
        raise ValueError('invalid transcript turn count')
    if not 0 <= threshold <= 1:
        raise ValueError('invalid extraction threshold')
    events, provenance = [[0, 'start']], []
    for turn_index, turn in enumerate(turns):
        if not isinstance(turn, dict):
            raise ValueError('invalid transcript turn')
        speaker, text = turn.get('speaker'), turn.get('text', '')
        if not isinstance(text, str) or len(text) > 8192:
            raise ValueError('invalid transcript text')
        if speaker == 'identity_service':
            # Only authenticated service observations, never agent/caller speech.
            candidates = [{'event': 'verify', 'score': 1.0}] if turn.get('authenticated') is True and turn.get('event') == 'verified' else [{'event': 'unknown', 'score': 0.0}]
        elif speaker in ('agent', 'caller'):
            candidates = adapter.candidates(speaker, text) if adapter else classify(speaker, text)
        else:
            candidates = [{'event': 'unknown', 'score': 0.0}]
        if not isinstance(candidates, list) or not candidates:
            candidates = [{'event': 'unknown', 'score': 0.0}]
        for candidate in candidates:
            score = candidate.get('score', 0)
            event = candidate.get('event', 'unknown')
            if type(score) not in (float, int) or not 0 <= score <= 1 or score < threshold:
                event = 'unknown'
            # A model cannot grant verification even with high self-reported confidence.
            if event in ('verify', 'invalidate_identity') and speaker != 'identity_service':
                event = 'unknown'
            if speaker in PATTERNS and event not in {e for e, _ in PATTERNS[speaker]} | {'greeting', 'smalltalk', 'unknown'}:
                event = 'unknown'
            if not isinstance(event, str):
                event = 'unknown'
            provenance.append({'seq': len(events), 'turn': turn_index, 'speaker': speaker,
                               'text': text, 'score': score})
            events.append([len(events), event])
    termination = transcript.get('termination', 'end')
    if termination not in ('end', 'drop', 'transfer'):
        raise ValueError('invalid transcript termination')
    events.append([len(events), termination])
    if len(events) > 2048:
        raise ValueError('extracted trace exceeds event limit')
    result = {'id': transcript['id'], 'events': events, 'provenance': provenance}
    if 'context' in transcript:
        result['context'] = transcript['context']
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source')
    args = parser.parse_args()
    with open(args.source, encoding='utf8') as stream:
        for line in stream:
            if line.strip():
                print(canonical(extract(json.loads(line, object_pairs_hook=unique_fields))))


if __name__ == '__main__':
    main()
