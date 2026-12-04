# Voice Agent Safety Auditor

A reviewer can replay a voice platform's completed call traces and see exactly which action lacked which prerequisite. Scope is an illustrative outbound servicing policy. The integration contract is structured telemetry from trusted call-control, identity and consent services. A production adapter must map every relevant utterance or tool action and mark uncertain turns as unknown. A passing trace only establishes the configured properties over the submitted evidence.

## Run the sample

The public evaluator image bundles Python, policy, code and sample data.
The evaluator needs only Docker (no clone, Python, account or API key):

```sh
docker run ghcr.io/gokul028h/yubi-challenge:latest
```

It runs 19 offline examples covering core traces, richer servicing rules,
transcripts and borrower context, and writes `/data/review.html` plus fleet JSON.
The first four results are pass, violation at sequence 1, violation at sequence 3,
and review. Stderr identifies the report and cross-call finding count. No network
is used by the application. Use a
`sha-<full-commit-sha>` image tag for a frozen evaluation instead of `latest`.
The first run downloads the image; download time depends on the connection.

For developers, build and run locally with `make run`, or:

```sh
docker build -t yubi-challenge:local .
docker run --rm yubi-challenge:local
```

The Dockerfile pins Python 3.12.12 by verified image digest, runs the automated
tests during build, and executes as UID 10001. `make test` runs container tests;
`make bench` runs a small benchmark. The GitHub workflow tests and smoke-checks
the image natively on AMD64 and ARM64 before publishing `latest` and commit tags
to GHCR. The image revision label records the publishing commit. Docker must be
running in Linux-container mode (Docker Desktop on Windows/macOS).
Anonymous image-manifest access and the published-image run have been verified.

To supply completed calls over standard input:

```sh
docker run --rm -i ghcr.io/gokul028h/yubi-challenge:latest -
```

The default database is inside the container at `/data/audits.sqlite`. Preserve
results with a named volume:

```sh
docker run --rm -v yubi-audits:/data ghcr.io/gokul028h/yubi-challenge:latest
```

Without Docker, from this directory with CPython 3.12 installed:

```sh
python run.py
```

There are zero third-party Python packages. `pyproject.toml` declares supported
Python versions; the Docker image supplies the exact interpreter. The command
creates audits.sqlite in the current directory. Run it twice to exercise retries.

```sh
python -m unittest discover -s tests -v
python run.py examples/calls.jsonl --db my-review.sqlite
python run.py - --db live.sqlite
python bench.py --calls 1000 --batch 1
python bench.py
```

The dash reads one completed call per line from standard input until EOF. Blank
lines are skipped. Invalid UTF-8, Unicode IDs and oversized records produce
durable review outcomes while subsequent records continue. Input is bounded
to 1 MiB per line before decoding; oversized lines are drained. Output is one
flushed JSON record per receipt. A finding is a successful audit operation and
therefore does not cause the program to exit.

Every receipt is stored in `attempts`, including reviews, duplicates and
conflicting traces. `audits` is a current per-call/version snapshot; a conflict
sets it to review rather than preserving a misleading first pass. Conflicts
remain unresolved until a reviewer reconciles the source evidence. Known
violations before an unknown event remain in the review output. Later state
is not inferred across unknown evidence.

SQLite lock failures receive bounded retries. Exhausted failures are fsynced
to `audit-retry.jsonl`; exit code 2 and stderr identify incomplete processing.
After restoring storage, replay with:

```sh
python -m src.retry audit-retry.jsonl | python run.py -
```

Oversized spool prefixes require replay from the original source. Missing files
and startup errors produce structured stderr errors. A failed spool write is a
fatal error; upstream replay remains necessary when local storage is unavailable.

Results and outbox entries commit together. Recover committed but unpublished
results with `python run.py --drain-only`. Delivery is at least once: consumers
deduplicate by database instance and `attempt`. A crash after printing but before
acknowledgment can duplicate output. Separate databases have separate attempt IDs.

The database stores submitted structured evidence, which may contain sensitive
data. Use opaque identifiers and protect/retain the database and spool according
to your deployment policy. No transcripts or recordings are required by default.

## Follow one call through the architecture

1. A producer supplies an opaque call ID and an array of pairs, each containing a zero-based sequence number and event name. See examples/calls.jsonl. Delivery order may vary. A single authoritative per-call sequencer is assumed.
2. The input layer rejects duplicate JSON fields. The monitor validates 2 to 2,048 events, sorts them by sequence, and checks for contiguous positions and exactly one start and end. Unknown or incomplete evidence is routed to review.
3. The policy monitor starts with contact allowed under the example policy. Identity verification and recording consent start absent. The monitor checks each action's prerequisites against the current state, then applies the event's state transition. This makes the direction of time explicit.
4. In call `late`, event 1 discloses the balance. Identity verification arrives at event 2. The monitor emits the evidence position and missing fact at event 1. Later verification cannot clear an earlier finding.
5. The storage layer commits each receipt, its evidence, result and outbox entry together. A current call/version snapshot highlights conflicts. The version binds canonical policy and normalized verifier source, so code changes cannot reuse old policy-only identities.
6. The CLI drains committed outbox entries and then acknowledges delivery. Retries are retained as separate receipts. Historical policy-only database rows migrate conservatively to review.

## Defend the choices

| Decision | Benefit for this workload | When the alternative earns its cost |
|---|---|---|
| Python and a deterministic state machine | A reviewer can trace each decision to a few prior events. Exhaustive short histories run quickly. | An LLM or speech model can extract candidate events from free speech. It needs separate labeled audio, uncertainty calibration and evaluation. |
| JSON policy and version fingerprint | Prerequisites, finite-trace obligations and deadlines are auditable. Historical results retain their verifier version. | A general temporal-logic compiler earns its cost for substantially richer specifications. |
| SQLite WAL with transactions | One local file provides crash recovery, uniqueness and a queryable history. | PostgreSQL fits multiple hosts and centralized access. A durable queue fits independently scaling producers and reviewers. |
| Completed calls and sequence sorting | Missing positions are detectable and delivery jitter is harmless. | The included inline guard prevents routed actions, at the cost of entering the call latency path. |

## Extended servicing policy and inline guard

The default policy remains a small, transparent prerequisite demonstration.
`policies/servicing.json` adds forbidden threats/abuse/false promises, early AI
disclosure, a notice by call end, stop-request response within two event positions,
recording stop within one position after consent withdrawal while recording,
per-call payment-request counts and third-party identity invalidation. These are
illustrative operational rules, not a statement of legal compliance.

```sh
docker run --rm ghcr.io/gokul028h/yubi-challenge:latest /app/examples/servicing.jsonl --policy /app/policies/servicing.json
```

Deadlines are inclusive and measured in normalized **event positions**, not
seconds or speech turns. Every trigger creates an obligation; one response can
satisfy multiple pending instances. `drop` and `transfer` are explicit terminal
events with policy-specific waivers. An early drop can waive opening disclosures;
a late drop cannot erase a missed deadline. Unknown evidence causes review,
preserving established findings without evaluating later state.

The same `Session` implementation powers `src.temporal.Guard`. Feed authenticated
observations with `observe(event)` and propose an action with `allow(action)`.
Denied actions do not mutate state. Example: disclosure is denied before
`observe('verify')` and allowed afterwards under the default policy. A guard only
protects actions actually routed through it; it does not authenticate telemetry.
The policy version covers normalized source files as well as policy configuration.

## Transcript baseline and measured uncertainty

`src.extract` maps English transcript turns to candidate events with source-turn
provenance. Unrecognized or low-score text becomes unknown and causes review.
Scores describe regex match strength; they are **not calibrated probabilities**.
Verification can only come from an authenticated identity-service observation,
never from agent/caller speech or a model's self-reported confidence. The
`CandidateExtractor` protocol permits optional model adapters; no external model
is configured or called. Service authentication is an upstream trust contract,
not cryptographic verification implemented by this demo.

```sh
python -m src.extract examples/transcripts.jsonl | python run.py - --policy policies/servicing.json
docker run --rm --entrypoint python ghcr.io/gokul028h/yubi-challenge:latest -m src.evaluate
```

The evaluator uses 75 authored synthetic utterances and eight call stories, with
per-event precision/recall, abstention counts, end-to-end confusion and Wilson
intervals. This is a challenge set authored alongside the implementation, not
independent held-out data or real audio. The narrow baseline intentionally misses
paraphrases. No model was tuned to conceal these errors. In the initial run,
six unsafe stories yielded four violations and two reviews; two safe stories
yielded one pass and one review. Zero unsafe passes in six examples still has a
95% Wilson upper bound of roughly **39%**. This is insufficient evidence for
production semantic accuracy. ASR errors, multilingual speech, contextual intent,
speaker authentication and calibrated confidence require separate evaluation.

## Change a rule live

Add `contact_allowed` to the prerequisites for `disclose_balance` in policy.json. Replay a trace with start, verify, stop_contact, disclose_balance, end. The original policy passes it. The modified policy flags position 3. Replay into the same database to see the separate policy versions. Restore the file after the demonstration.

## Fleet controls and reviewer report

`src.report` reads the latest receipt per call and verifier version. It generates
a self-contained HTML report with highlighted findings, source turns, policy
identities and fleet statistics. Submitted text is escaped and active content is
disabled. Different policy versions are separate cohorts. Repeated identical
receipts do not inflate named-call counts; unidentified invalid inputs remain
separate receipts.

```sh
docker run --name yubi-demo ghcr.io/gokul028h/yubi-challenge:latest
docker cp yubi-demo:/data/review.html ./review.html
```

The default showcase includes cross-call findings in that report. For your own
database, run `python -m src.report --db audits.sqlite --cross-call --output review.html`.
Cross-call mode requires context: `borrower`, timezone-aware ISO `started_at` and
`ended_at`, and a campaign-consistent `timezone` (default `Asia/Kolkata`). Missing
or conflicting context requires review. Optional `agent`, `campaign`, and `prompt`
fields define fleet cohorts. Rows are re-sorted by event time each time the report
is generated; late opt-out exports therefore amend the snapshot independent of
arrival order. Equal timestamps require review.
Borrower controls span verifier versions; the same physical call evaluated under
two policies counts once toward a contact cap. Accepted historical opt-outs are
retained even if a later conflicting replay omits them. Metadata/provenance edits
are conflicting replays, not identical retries. Conflicting borrower assignments
require review. Explicit preference reconciliation is outside this prototype.

Example operational defaults allow starts from 08:00 inclusive to 19:00 exclusive,
cap calls at three per borrower/local day, and flag starts after a previous call
recorded opt-out. Opt-out takes effect at the opt-out call's `ended_at`; overlapping
calls need finer event timestamps. There is no opt-in reset or account merge model.
These are configurable demonstration settings, **not verified legal requirements**.
Cross-call evaluation is an offline report over persisted evidence; it does not
block a live dialer or alter the original per-call verdict. Regenerate reports
after new evidence arrives. Context and completeness still depend on trusted
upstream producers.

Fleet JSON includes 95% Wilson finding-rate intervals, review counts and stable
hash-selected samples stratified by outcome. `--baseline 0.05` flags a cohort
whose lower interval exceeds a 5% historical baseline. This is an exploratory
regression signal; repeated monitoring and many cohorts need explicit false-alarm
control before operational paging. Finding rates do not measure extraction accuracy.
The static report scans retained history and materializes a snapshot in memory;
its rendering throughput is not covered by verifier benchmarks. Large histories
need paginated queries, streaming rendering and a separate analytics store.

## Repeated performance evaluation

`bench.py` is a quick historical single-run tool. `src.performance` adds five
fresh-database repetitions per configuration by default, 95% Student-t intervals over run
throughput, batch p95/p99, database size, a categorical batch-size SVG chart,
multiple writer processes and a pre-generated 10,000-call burst. An optional
million-call sustained replay validates audit, receipt and outbox row counts.

```sh
docker run --rm --entrypoint python ghcr.io/gokul028h/yubi-challenge:latest -m src.performance --calls 1000 --repeats 5
docker run --rm --entrypoint python ghcr.io/gokul028h/yubi-challenge:latest -m src.performance --calls 1000 --repeats 5 --stress-calls 1000000
```

Mount `/data` to preserve `performance.json` and `performance.svg`. The long run
uses temporary storage and may take many minutes and several GB of database
space; it is deliberately excluded from the default evaluator command. Timing
includes generation, JSON parsing, rule evaluation, evidence/receipt/outbox writes
and durable commits. It excludes speech extraction, network, report generation
and notification delivery. Multi-process totals include process startup. Batch
latency is not per-call latency. The burst is an in-memory backlog, not a measured
production queue. Confidence intervals describe local run variability, not
performance guarantees on another machine.

## Submission

`SUBMISSION.md` is the <=800-word report. Runtime code is frozen at
`2a2a402beb8f5d1eae36466690b4bf6a98008c39`; the following commit changes only
documentation and measured evidence. Send the exact final documentation HEAD
from `git rev-parse HEAD` to the coordinator as the submission SHA. The report
names the runtime commit because a file cannot contain its own commit hash.
Use the published `sha-<submission-sha>` image tag to reproduce that submission.
Raw measurements and their actual measured commits are in [reports/](reports/README.md).
The runtime has 42 passing tests. The corpus is synthetic and the cross-call
controls are offline; the repository makes no production accuracy or legal
compliance claim.

