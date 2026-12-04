# Problem 4 — AI Voice Agent Safety & Invariant Verification

Candidate Name: Gokul Raj P  
Institution & Roll Identifier: Vellore Institute of Technology | 23BCE0999  
GitHub Repository Link: https://github.com/gokul028h/yubi-challenge  
Target Commit Hash: 2a2a402beb8f5d1eae36466690b4bf6a98008c39

The target above freezes runtime code. The subsequent documentation/evidence-only
commit is the submission HEAD; provide its exact SHA externally to the coordinator.

## 1. Problem definition

Audit evidence from autonomous voice agents at 100,000 calls/day, explaining
policy violations without treating missing evidence as safe. This prototype
validates submitted event telemetry and an English transcript baseline; it does
not establish completeness or authenticity of upstream evidence.

## 2. Solution approach with use case

1. Run the public Docker image; it executes 19 offline examples and saves a report.
2. Submit sequenced telemetry or extract candidate events from transcript turns.
3. Check prerequisites before applying transitions. Balance disclosure before
verification remains a breach even if verification arrives later.
4. Persist every receipt, including reviews and conflicts, and recover output
through a transactional outbox. Review source turns and fleet context in HTML.

Deterministic monitoring makes decisions replayable. Unrecognized speech abstains
instead of granting identity or consent. An optional model-adapter interface is
provided; no external model or API key is required.

## 3. User interface design

JSONL supports automated ingestion. The escaped, self-contained reviewer HTML
highlights offending positions, transcript provenance, policy versions, review
reasons and cohort statistics. The default container requires one docker-run
command, with no source checkout or dependency installation.

## 4. System architecture and technical approach

For action a at t, check Required(a) against the state immediately before t, then
apply effects. A shared incremental Session powers post-call audits and an inline
pre-action guard. The servicing policy adds forbidden events, bounded response
obligations, disclosure deadlines, counters and explicit drop/transfer endings.
Deadlines use event positions, not wall-clock time. Sorting costs O(n log n).
SQLite WAL transactions bind evidence, receipt and outbox. Versions fingerprint
canonical policy and normalized source. Cross-call snapshots sort event time,
retain opt-outs across policy versions and count physical calls once.

## 5. Invariants, concurrency and edge conditions

Denied guard proposals never mutate accepted state. Unknown evidence retains
established findings and requires review. Conflicting metadata/replays cannot
preserve a final pass or erase recorded opt-outs. Binary ingestion bounds input
before decoding; storage failures use bounded retries and a durable retry spool.
Delivery is at least once with receipt-based deduplication. Forty-two tests cover
bounded independent oracles, malformed input, concurrent receipts, deadlines,
policy validation, recovery, cross-call ordering and HTML injection.

## 6. Empirical benchmarks and performance metrics

Docker/WSL2 Linux AMD64, Python 3.12.12, four visible logical CPUs, shared desktop.
Five 1,000-call repetitions per configuration use fresh databases and seeds 41–45.
At batch 1,000, mean throughput was 1,369.7 calls/s; approximate 95% Student-t
interval 1,120.3–1,619.1. A 10,000-call burst drained in 8.01 s.
A separate earlier default-path million-call replay took 930.66 s and retained
2.63 GB; audit, receipt and outbox counts each matched one million. reports/ records
exact measured commits, raw samples and exclusions. Timings exclude speech,
network and delivery. Shared-machine intervals are noisy.

Seventy-five authored phrases and eight stories expose semantic limits: four of
six unsafe stories were detected and two required review. Zero unsafe passes in
six has a Wilson upper bound around 39%; no production accuracy claim follows.

## 7. Trade-offs and scalability limits

SQLite serializes writes; extra writers did not establish a clear gain. At 10×
daily volume, measured retention approaches 2.63 GB/day before media and backups.
Partition ingestion behind a durable queue and use PostgreSQL/analytics storage
when contention or history scans dominate. Static reports materialize history;
their large-scale rendering is unbenchmarked. Cross-call rules are offline,
illustrative operational settings, not verified legal compliance or a dialer gate.

## 8. AI assistance audit log

OpenAI Codex assisted implementation, tests and documentation; the original log
attributes GPT-6 and this iteration used GPT-6.1-sol. AI-assisted cross-call logic
initially grouped preferences by policy, resetting opt-outs after version changes.
Review identified the error; borrower-wide history, physical-call deduplication
and regression tests corrected it. Transcript/model output also required explicit
abstention for malformed scores and invalid bytes.
