"""Generate a self-contained escaped HTML reviewer report and JSON metrics."""
import argparse
import html
import json
from pathlib import Path
import sqlite3
from .fleet import cross_call, load_latest, summarize


def render(rows, groups):
    escape = lambda value: html.escape(str(value), quote=True)
    cards = []
    for row in rows:
        findings = row.get('findings', []) + row.get('cross_call_findings', [])
        status = 'review' if row['status'] == 'review' or row.get('requires_review') else ('violation' if findings else 'pass')
        positions = {finding.get('seq') for finding in findings}
        evidence = row.get('evidence') or {}
        provenance = evidence.get('provenance')
        sources = {p.get('seq'): p for p in provenance if isinstance(p, dict) and type(p.get('seq')) is int} if isinstance(provenance, list) else {}
        timeline = []
        raw_events = evidence.get('events')
        for event in raw_events if isinstance(raw_events, list) else []:
            if not isinstance(event, list) or len(event) != 2:
                continue
            seq, kind = event
            if type(seq) is not int or not isinstance(kind, str):
                continue
            source = sources.get(seq, {})
            timeline.append('<tr class="%s"><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                'flagged' if seq in positions else '', escape(seq), escape(kind), escape(source.get('text', ''))))
        details = ''.join('<li>' + escape(json.dumps(f, ensure_ascii=False)) + '</li>' for f in findings)
        reason = row.get('reason') or row.get('context_reason') or ''
        cards.append('<article><h2>%s <span class="%s">%s</span></h2><p>Receipt %s · Policy <code>%s</code></p><p>%s</p><ul>%s</ul><table><tr><th>Position</th><th>Event</th><th>Source turn</th></tr>%s</table></article>' % (
            escape(row.get('id') or 'Unidentified input'), status, status, escape(row.get('attempt')), escape(row['policy']), escape(reason), details, ''.join(timeline)))
    summaries = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        escape(g['agent']), escape(g['campaign']), escape(g['prompt']), g['calls'],
        escape(f"{g['finding_rate']:.1%} [{g['wilson95'][0]:.1%}, {g['wilson95'][1]:.1%}]"), g['review']) for g in groups)
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Voice Agent Safety Review</title><style>
body{font:16px system-ui,sans-serif;background:#edf2f7;color:#172638;margin:0}main{max-width:1100px;margin:auto;padding:32px}
h1{font-size:36px;margin-bottom:8px}h2{font-size:21px}p{line-height:1.6;overflow-wrap:anywhere}
article,section{background:white;border:1px solid #ccd8e3;border-radius:12px;padding:22px;margin:24px 0;overflow:auto}
table{width:100%%;border-collapse:collapse}td,th{text-align:left;padding:10px;border-bottom:1px solid #dbe3ec;overflow-wrap:anywhere}
th{background:#f1f5f9}.flagged{background:#fff0ed}.pass{color:#176747}.violation{color:#b82b20}.review{color:#805500}
span{font-size:14px;padding:5px 10px;background:#f1f5f9;border-radius:6px}code{font-size:12px}
@media print{body{background:white}article{break-inside:avoid}main{padding:0}}
</style><main><h1>Voice Agent Safety Review</h1><p>Latest receipt per call and verifier version. Unknown evidence remains review. Findings can coexist with review. Source text and event positions explain each decision.</p>
<section><h2>Fleet snapshot</h2><p>Finding-rate intervals are 95%% Wilson intervals over this submitted sample, not estimates of semantic accuracy. Review rates must be assessed separately. Groups include policy version.</p>
<table><tr><th>Agent</th><th>Campaign</th><th>Prompt</th><th>Calls</th><th>Findings [95%% interval]</th><th>Review</th></tr>%s</table></section>%s</main></html>''' % (summaries, ''.join(cards))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', default='audits.sqlite')
    parser.add_argument('--output', default='review.html')
    parser.add_argument('--cross-call', action='store_true')
    parser.add_argument('--timezone', default='Asia/Kolkata')
    parser.add_argument('--daily-cap', type=int, default=3)
    parser.add_argument('--baseline', type=float)
    args = parser.parse_args()
    if args.baseline is not None and not 0 <= args.baseline <= 1:
        parser.error('--baseline must be between 0 and 1')
    # Read-only: a typo cannot silently create a new empty audit database.
    with sqlite3.connect(Path(args.db).resolve().as_uri() + '?mode=ro', uri=True) as db:
        rows = load_latest(db)
    if args.cross_call:
        cross_call(rows, args.timezone, args.daily_cap)
    groups = summarize(rows, args.baseline)
    Path(args.output).write_text(render(rows, groups), encoding='utf8')
    Path(args.output).with_suffix('.json').write_text(json.dumps(groups, indent=2), encoding='utf8')
    print(json.dumps({'report': args.output, 'receipts': len(rows), 'groups': len(groups)}))


if __name__ == '__main__':
    main()
