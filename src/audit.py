"""A closed event vocabulary and a replayable temporal policy."""
import hashlib
import json
from pathlib import Path

POLICY_PATH = Path(__file__).resolve().parents[1] / "policy.json"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


class Monitor:
    def __init__(self, path=POLICY_PATH):
        self.policy = json.loads(Path(path).read_text(encoding="utf8"))
        self.version = hashlib.sha256(canonical(self.policy).encode()).hexdigest()
        self.events = set(self.policy["events"])

    def check(self, call):
        if not isinstance(call, dict) or set(call) != {"id", "events"}:
            raise ValueError("expected id and events")
        key, events = call["id"], call["events"]
        if not isinstance(key, str) or not 1 <= len(key.strip()) <= 128:
            raise ValueError("invalid call id")
        if not isinstance(events, list) or not 2 <= len(events) <= 2048:
            raise ValueError("invalid event count")
        ordered = []
        for event in events:
            if not isinstance(event, list) or len(event) != 2:
                raise ValueError("expected [sequence, event]")
            seq, kind = event
            if type(seq) is not int or not isinstance(kind, str) or kind not in self.events:
                raise ValueError("invalid sequence or unknown event")
            ordered.append((seq, kind))
        ordered.sort()
        active = set(self.policy["initial"])
        findings = []
        for position, (seq, kind) in enumerate(ordered):
            if seq != position:
                raise ValueError("missing or duplicate sequence")
            if (position == 0) != (kind == "start") or (position == len(events)-1) != (kind == "end"):
                raise ValueError("invalid call boundaries")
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

