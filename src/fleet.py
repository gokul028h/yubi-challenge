"""Snapshot fleet audit: event-time ordering, grouped rates and human-QA samples.

Cross-call rules here are example operational settings, not legal advice. They
are recomputed over all latest receipts, so late arrival order cannot erase an
earlier opt-out. This is an offline audit, not a real-time contact gate.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from zoneinfo import ZoneInfo


def wilson(successes, count):
    if count == 0:
        return [None, None]
    if not 0 <= successes <= count:
        raise ValueError('invalid binomial counts')
    z = 1.959963984540054
    p = successes / count
    denominator = 1 + z*z/count
    center = (p + z*z/(2*count)) / denominator
    radius = z * math.sqrt(p*(1-p)/count + z*z/(4*count*count)) / denominator
    return [max(0, center-radius), min(1, center+radius)]


def aware(value):
    if not isinstance(value, str):
        raise ValueError('timestamp must be ISO text')
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.utcoffset() is None:
        raise ValueError('timezone offset required')
    return result


def load_latest(db):
    history = defaultdict(set)
    for evidence, result in db.execute("SELECT evidence,result FROM attempts WHERE evidence LIKE '%stop_contact%' OR evidence LIKE '%caller_requests_stop%'"):
        previous = json.loads(evidence)
        verdict = json.loads(result)
        if not isinstance(previous, dict) or verdict.get('status') not in ('pass', 'violation'):
            continue
        context = previous.get('context') or {}
        if not isinstance(context, dict) or not isinstance(context.get('borrower'), str):
            continue
        if any(isinstance(e, list) and len(e) == 2 and e[1] in ('stop_contact', 'caller_requests_stop') for e in previous.get('events', [])):
            try:
                moment = aware(context['ended_at']).isoformat()
                history[context['borrower']].add((moment, previous['id']))
            except (KeyError, ValueError, TypeError):
                pass
    rows = db.execute('''SELECT a.result,a.evidence FROM attempts a JOIN
        (SELECT call,policy,MAX(attempt) last FROM attempts WHERE call IS NOT NULL
         GROUP BY call,policy) latest ON a.attempt=latest.last
        UNION ALL SELECT result,evidence FROM attempts WHERE call IS NULL''')
    output = []
    for result, evidence in rows:
        row = json.loads(result)
        decoded = json.loads(evidence) if evidence else None
        row['evidence'] = decoded if isinstance(decoded, dict) else None
        context = (row['evidence'] or {}).get('context') or {}
        if isinstance(context, dict) and isinstance(context.get('borrower'), str):
            row['historical_opt_outs'] = list(history[context['borrower']])
        output.append(row)
    return output


def cross_call(rows, timezone_name='Asia/Kolkata', daily_cap=3, start_hour=8, end_hour=19):
    if type(daily_cap) is not int or daily_cap < 1 or not 0 <= start_hour < end_hour <= 24:
        raise ValueError('invalid cross-call settings')
    zone = timezone.utc if timezone_name == 'UTC' else ZoneInfo(timezone_name)
    borrowers = defaultdict(list)
    call_borrowers = defaultdict(set)
    for row in rows:
        context = (row.get('evidence') or {}).get('context') or {}
        if isinstance(context, dict) and isinstance(context.get('borrower'), str):
            call_borrowers[row.get('id')].add(context['borrower'])
    for row in rows:
        evidence = row.get('evidence') or {}
        context = evidence.get('context') or {}
        try:
            if not isinstance(row.get('id'), str):
                raise ValueError('call id unavailable')
            if not isinstance(context, dict):
                raise ValueError('context must be object')
            borrower = context['borrower']
            if not isinstance(borrower, str) or not borrower.strip() or len(borrower) > 128:
                raise ValueError('invalid borrower')
            if context.get('timezone', timezone_name) != timezone_name:
                raise ValueError('context timezone differs from campaign timezone')
            started, ended = aware(context['started_at']), aware(context['ended_at'])
            if ended < started:
                raise ValueError('call ends before start')
            row['_started'], row['_ended'] = started, ended
            row['_local'] = started.astimezone(zone)
            if len(call_borrowers[row.get('id')]) > 1:
                row['requires_review'] = True
                row['context_reason'] = 'borrower changed across versions of the same call'
            borrowers[borrower].append(row)
        except (KeyError, ValueError, TypeError) as error:
            row['requires_review'] = True
            row['context_reason'] = 'missing/invalid borrower context: ' + str(error)
    for group in borrowers.values():
        # Policy changes must not reset borrower preferences or inflate call counts.
        physical = defaultdict(list)
        for row in group:
            physical[row.get('id')].append(row)
        calls = sorted(physical.values(), key=lambda versions: (versions[0]['_started'], versions[0].get('id') or ''))
        ambiguous = any(len({(r['_started'], r['_ended']) for r in versions}) != 1 for versions in calls)
        counts = Counter()
        # All observed opt-outs, including uncertain calls, remain conservative evidence.
        optouts = [(row['_ended'], row.get('id')) for row in group if any(
            isinstance(event, list) and len(event) >= 2 and event[1] in ('stop_contact', 'caller_requests_stop')
            for event in (row.get('evidence') or {}).get('events', []))]
        for row in group:
            optouts.extend((aware(moment), call_id) for moment, call_id in row.get('historical_opt_outs', []))
        ties = Counter(versions[0]['_started'] for versions in calls)
        for versions in calls:
            row = versions[0]
            local = row['_local']
            counts[local.date()] += 1
            extra = []
            if not start_hour <= local.hour < end_hour:
                extra.append({'rule': 'calling_hours', 'seq': 0, 'detail': 'outside configured local start window'})
            if any(optout <= row['_started'] and call_id != row.get('id') for optout, call_id in optouts):
                extra.append({'rule': 'persistent_opt_out', 'seq': 0, 'detail': 'earlier call recorded opt-out'})
            if counts[local.date()] > daily_cap:
                extra.append({'rule': 'daily_call_cap', 'seq': 0, 'detail': 'configured daily cap exceeded'})
            for version in versions:
                if ambiguous or ties[row['_started']] > 1:
                    version['requires_review'] = True
                    version['context_reason'] = 'conflicting metadata or equal start timestamps; call order uncertain'
                version['cross_call_findings'] = list(extra)
    for row in rows:
        for key in ('_started', '_ended', '_local'):
            row.pop(key, None)
    return rows


def summarize(rows, baseline=None, sample_per_stratum=2):
    groups = defaultdict(list)
    for row in rows:
        context = ((row.get('evidence') or {}).get('context') or {})
        if not isinstance(context, dict):
            context = {}
        key = tuple(str(context.get(field, 'unassigned')) for field in ('agent', 'campaign', 'prompt')) + (row['policy'],)
        groups[key].append(row)
    output = []
    for key, group in sorted(groups.items()):
        # Review is never silently counted as safe.
        unsafe = sum(bool(row.get('findings') or row.get('cross_call_findings')) for row in group)
        review = sum(row['status'] == 'review' or bool(row.get('requires_review')) for row in group)
        interval = wilson(unsafe, len(group))
        by_status = defaultdict(list)
        for row in group:
            status = 'review' if row['status'] == 'review' or row.get('requires_review') else ('violation' if row.get('findings') or row.get('cross_call_findings') else 'pass')
            by_status[status].append(row)
        sample = []
        for status, stratum in sorted(by_status.items()):
            ranked = sorted(stratum, key=lambda row: hashlib.sha256(str(row.get('id')).encode()).hexdigest())
            sample.extend({'id': row.get('id'), 'status': status} for row in ranked[:sample_per_stratum])
        output.append({'agent': key[0], 'campaign': key[1], 'prompt': key[2], 'policy': key[3],
                       'calls': len(group), 'with_findings': unsafe, 'review': review,
                       'finding_rate': unsafe/len(group), 'wilson95': interval,
                       'regression_signal': baseline is not None and interval[0] > baseline,
                       'qa_sample': sample})
    return output
