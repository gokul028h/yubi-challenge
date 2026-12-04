"""A closed event vocabulary and a replayable temporal policy."""
import hashlib
import json
from pathlib import Path
from .temporal import Session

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
        required = {'events', 'facts', 'initial', 'requires', 'effects'}
        optional = {'forbidden', 'obligations', 'responses', 'limits', 'terminals'}
        if not isinstance(p, dict) or not required <= set(p) or not set(p) <= required | optional:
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
            if not isinstance(effect, list) or not effect:
                raise ValueError('invalid policy effect')
            effects = [effect] if isinstance(effect[0], str) else effect
            for pair in effects:
                if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], str) or pair[0] not in p['facts'] or type(pair[1]) is not bool:
                    raise ValueError('invalid policy effect')
        for field in ('forbidden', 'terminals'):
            values = p.get(field, ['end'] if field == 'terminals' else [])
            if not isinstance(values, list) or any(not isinstance(e, str) or e not in p['events'] for e in values):
                raise ValueError('invalid ' + field)
        if 'end' not in p.get('terminals', ['end']) or 'start' in p.get('terminals', []):
            raise ValueError('invalid terminals')
        names = set()
        for field, keys in [('obligations', {'name', 'event', 'by', 'waive_on'}),
                            ('responses', {'name', 'trigger', 'response', 'within'}),
                            ('limits', {'event', 'max'})]:
            if not isinstance(p.get(field, []), list):
                raise ValueError('invalid rule list')
            for rule in p.get(field, []):
                if not isinstance(rule, dict) or not keys <= set(rule) or not set(rule) <= keys | ({'when_fact'} if field == 'responses' else set()):
                    raise ValueError('invalid rule schema')
                if 'when_fact' in rule and rule['when_fact'] not in p['facts']:
                    raise ValueError('unknown response condition fact')
                for key in ('event', 'trigger', 'response'):
                    if key in rule and (not isinstance(rule[key], str) or rule[key] not in p['events']):
                        raise ValueError('unknown rule event')
                if 'name' in rule:
                    if not isinstance(rule['name'], str) or not rule['name'] or rule['name'] in names:
                        raise ValueError('invalid or duplicate rule name')
                    names.add(rule['name'])
                for key in ('by', 'within', 'max'):
                    if key in rule and not (key == 'by' and rule[key] is None):
                        if type(rule[key]) is not int or rule[key] < (1 if key == 'within' else 0):
                            raise ValueError('invalid deadline or limit')
                if 'waive_on' in rule and (not isinstance(rule['waive_on'], list) or
                        any(e not in p.get('terminals', ['end']) for e in rule['waive_on'])):
                    raise ValueError('invalid terminal waiver')

    def check(self, call):
        if not isinstance(call, dict) or not {'id', 'events'} <= set(call) or not set(call) <= {'id', 'events', 'context', 'provenance'}:
            raise ValueError("expected id and events")
        if 'context' in call and not isinstance(call['context'], dict):
            raise ValueError('invalid context')
        if 'provenance' in call and not isinstance(call['provenance'], list):
            raise ValueError('invalid provenance')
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
        session = Session(self.policy)
        terminals = self.policy.get('terminals', ['end'])
        for position, (seq, kind) in enumerate(ordered):
            if seq != position:
                raise ValueError("missing or duplicate sequence")
            if (position == 0) != (kind == "start") or (position == len(events)-1) != (kind in terminals):
                raise ValueError("invalid call boundaries")
            if kind not in self.events:
                raise IncompleteEvidence('unknown event at sequence ' + str(seq), session.findings)
            session.observe(kind)
        normalized = ordered
        if 'context' in call or 'provenance' in call:
            normalized = {'events': ordered, **{field: call[field] for field in ('context', 'provenance') if field in call}}
        digest = hashlib.sha256(canonical(normalized).encode()).hexdigest()
        return key, digest, session.findings

