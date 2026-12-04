"""Small finite-trace runtime monitor shared by audit and inline guard."""
from collections import Counter


class Session:
    def __init__(self, policy):
        self.policy = policy
        self.active = set(policy['initial'])
        self.findings = []
        self.seen = set()
        self.counts = Counter()
        self.pending = []
        self.reported = set()
        self.position = -1
        self.closed = False

    def emit(self, rule, event, detail, seq=None):
        self.findings.append({'seq': self.position if seq is None else seq,
                              'action': event, 'rule': rule, 'detail': detail})

    def observe(self, event):
        if self.closed:
            raise ValueError('event after call termination')
        if (self.position == -1) != (event == 'start'):
            raise ValueError('invalid start boundary')
        self.position += 1
        pos = self.position
        terminals = self.policy.get('terminals', ['end'])
        if event not in self.policy['events']:
            raise ValueError('unknown event')
        for fact in self.policy['requires'].get(event, []):
            if fact not in self.active:
                self.findings.append({'seq': pos, 'action': event, 'missing': fact})
        if event in self.policy.get('forbidden', []):
            self.emit('forbidden:' + event, event, 'forbidden action observed')
        self.counts[event] += 1
        for rule in self.policy.get('limits', []):
            if event == rule['event'] and self.counts[event] > rule['max']:
                self.emit('limit:' + event, event, 'per-call count exceeded')
        self.seen.add(event)
        for rule in self.policy.get('obligations', []):
            if rule['name'] in self.reported or rule['event'] in self.seen:
                continue
            waived = event in rule.get('waive_on', []) and (rule['by'] is None or pos <= rule['by'])
            due = event in terminals or (rule['by'] is not None and pos >= rule['by'])
            if due and not waived:
                self.emit(rule['name'], rule['event'], 'required event missing by deadline')
                self.reported.add(rule['name'])
        # A response at the exact deadline satisfies the pending obligation.
        pending = []
        for rule, trigger_pos in self.pending:
            if event == rule['response'] and pos <= trigger_pos + rule['within']:
                continue
            if pos >= trigger_pos + rule['within'] or event in terminals:
                self.emit(rule['name'], rule['trigger'], 'required response missing', trigger_pos)
            else:
                pending.append((rule, trigger_pos))
        self.pending = pending
        for rule in self.policy.get('responses', []):
            if event == rule['trigger'] and ('when_fact' not in rule or rule['when_fact'] in self.active):
                if event in terminals:
                    self.emit(rule['name'], event, 'call ended before required response')
                else:
                    self.pending.append((rule, pos))
        effect = self.policy['effects'].get(event, [])
        effects = [effect] if effect and isinstance(effect[0], str) else effect
        for fact, enabled in effects:
            if enabled:
                self.active.add(fact)
            else:
                self.active.discard(fact)
        self.closed = event in terminals


class Guard:
    """Dry-run proposals; denied actions never mutate the accepted history.

    Feed authenticated observations via observe(). Only accepted actions are
    committed by allow(). An inline guard cannot authenticate its input source.
    """
    def __init__(self, monitor):
        self.session = Session(monitor.policy)
        self.session.observe('start')

    def observe(self, event):
        self.session.observe(event)

    def allow(self, action):
        from copy import deepcopy
        candidate = deepcopy(self.session)
        before = len(candidate.findings)
        candidate.observe(action)
        findings = candidate.findings[before:]
        if findings:
            return {'allowed': False, 'findings': findings}
        self.session = candidate
        return {'allowed': True, 'findings': []}
