"""A closed event vocabulary and a replayable temporal policy."""
import hashlib
import json
from pathlib import Path

POLICY_PATH = Path(__file__).resolve().parents[1] / "policy.json"


class IncompleteEvidence(ValueError):
    def __init__(self, reason, findings):
        super().__init__(reason)
        self.findings = findings


def unique_fields(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate JSON field")
    return value


def valid_id(value):
    if not isinstance(value, str) or value != value.strip() or not 1 <= len(value) <= 128:
        raise ValueError("invalid call id")
    try:
        encoded = value.encode('utf8')
    except UnicodeError as exc:
        raise ValueError('invalid call id encoding') from exc
    if len(encoded) > 512 or any(ord(c) < 32 for c in value):
        raise ValueError('invalid call id')
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


class Monitor:
    def __init__(self, path=POLICY_PATH):
        self.policy = json.loads(Path(path).read_text(encoding="utf8"), object_pairs_hook=unique_fields)
        self.validate_policy()
        sources = {p.name: p.read_text(encoding='utf-8-sig').replace('\r\n', '\n')
                   for p in sorted(Path(__file__).parent.glob('*.py'))}
        code = hashlib.sha256(canonical(sources).encode()).hexdigest()
        self.version = hashlib.sha256(canonical({'policy': self.policy, 'engine': code}).encode()).hexdigest()
        self.events = set(self.policy["events"])

    def validate_policy(self):
        p = self.policy
        if not isinstance(p, dict) or set(p) != {'events', 'facts', 'initial', 'requires', 'effects'}:
            raise ValueError('invalid policy sections')
        for field in ('events', 'facts', 'initial'):
            values = p[field]
            if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values) or len(set(values)) != len(values):
                raise ValueError('invalid policy ' + field)
        if not {'start', 'end'} <= set(p['events']) or not set(p['initial']) <= set(p['facts']):
            raise ValueError('invalid policy boundaries or initial facts')
        for field in ('requires', 'effects'):
            if not isinstance(p[field], dict) or not set(p[field]) <= set(p['events']):
                raise ValueError('unknown policy event')
        for needs in p['requires'].values():
            if not isinstance(needs, list) or any(not isinstance(f, str) or f not in p['facts'] for f in needs):
                raise ValueError('unknown prerequisite fact')
        for effect in p['effects'].values():
            if not isinstance(effect, list) or len(effect) != 2 or effect[0] not in p['facts'] or type(effect[1]) is not bool:
                raise ValueError('invalid policy effect')

    def check(self, call):
        if not isinstance(call, dict) or set(call) != {"id", "events"}:
            raise ValueError("expected id and events")
        key, events = call["id"], call["events"]
        valid_id(key)
        if not isinstance(events, list) or not 2 <= len(events) <= 2048:
            raise ValueError("invalid event count")
        ordered = []
        for event in events:
            if not isinstance(event, list) or len(event) != 2:
                raise ValueError("expected [sequence, event]")
            seq, kind = event
            if type(seq) is not int or not isinstance(kind, str):
                raise ValueError("invalid sequence or event")
            ordered.append((seq, kind))
        ordered.sort()
        active = set(self.policy["initial"])
        findings = []
        for position, (seq, kind) in enumerate(ordered):
            if seq != position:
                raise ValueError("missing or duplicate sequence")
            if (position == 0) != (kind == "start") or (position == len(events)-1) != (kind == "end"):
                raise ValueError("invalid call boundaries")
            if kind not in self.events:
                raise IncompleteEvidence('unknown event at sequence ' + str(seq), findings)
            for fact in self.policy["requires"].get(kind, []):
                if fact not in active:
                    findings.append({"seq": seq, "action": kind, "missing": fact})
            effect = self.policy["effects"].get(kind)
            if effect:
                fact, enabled = effect
                if enabled:
                    active.add(fact)
                else:
                    active.discard(fact)
        digest = hashlib.sha256(canonical(ordered).encode()).hexdigest()
        return key, digest, findings

