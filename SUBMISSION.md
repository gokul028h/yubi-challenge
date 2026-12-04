# Problem 4 — AI Voice Agent Safety & Invariant Verification

Candidate Name: Gokul Raj P  
Institution & Roll Identifier: Vellore Institute of Technology | 23BCE0999  
GitHub Repository Link: [Accessible repository URL]  
Target Commit Hash: [Supply frozen SHA with coordinator submission]

## 1. Problem definition

Audit 100,000 completed voice calls daily for temporal policy violations. A reviewer needs the exact offending action and the policy under which it was judged. Missing evidence must never produce a passing verdict.

## 2. Solution approach with use case

A voice platform exports sequenced action telemetry. An operator streams completed traces to the auditor. Suppose an agent discloses a balance and verifies identity one turn later. Both events are present, but only their order establishes the breach. The reviewer receives the position of the disclosure and its missing prerequisite. Deferred auditing tolerates delivery jitter at the cost of detection after call completion.

## 3. User interface design

A JSON-lines CLI supports terminal demonstrations, pipes and batch replay. Each valid result includes call ID, policy fingerprint, verdict and evidence. Ambiguous input produces a review record with a reason. Review records go to the output stream and require a downstream review sink.

## 4. System architecture and technical approach

For action a at position t, report each member of Required(a) absent from state S immediately before t. Apply the event's grant or revocation after evaluation. A Python set implements state membership. Sorting n events costs O(n log n) time and O(n) memory for this fixed policy. SQLite stores findings and trace digests under a unique (call, policy) key. The policy fingerprint binds results to the exact canonical policy configuration.

## 5. Invariants, concurrency and edge conditions

Only prior verification permits balance disclosure. Recording initiation requires current consent. Payment requests require verification and contact eligibility. A write transaction preserves the first valid trace per call and policy. Identical retries reproduce the result. Conflicts require review. Tests cover concurrent retries, duplicate fields, unknown evidence, sequence gaps, revoked consent, opt-out and 364 identity histories against an independent backwards-looking oracle.

## 6. Empirical benchmarks and performance metrics

Windows 10 build 19045, AMD64, CPython 3.10.11, local temporary SQLite WAL database, one writer, seed 41. Each synthetic call contains 8–28 uniformly selected actions plus boundaries, with shuffled delivery. Timings include generation, JSON encoding and parsing, validation, evaluation and commit. They exclude audio, network and result delivery. A 100,000-call run in batches of 100 took 48.29 seconds (2,070.6 calls/s). Median batch latency was 43.91 ms and p95 was 83.67 ms. A separate 1,000-call single-commit-per-call run achieved 495.4 calls/s with p95 2.66 ms. Daily mean demand is 1.16 calls/s. These are local synthetic measurements from one run per configuration.

## 7. Trade-offs and scalability limits

At ten times daily volume, mean demand is 11.57 calls/s. Burst arrival rate, disk commit latency and accumulated storage matter more than this average. SQLite serializes writers. Partition by call ID behind a durable queue if writer contention or backlog grows. Retain replayable source evidence and monitor review volume separately. Semantic accuracy depends on authenticated, complete upstream event extraction. The benchmark measures the verifier alone.

## 8. AI assistance audit log

OpenAI Codex (GPT-6) assisted with implementation, tests, documentation and execution. Its initial parser accepted repeated JSON keys. A crafted call supplied two event arrays and the second hid a disclosure, yielding a pass. The corrected decoder inspects key pairs, rejects duplicates and routes the input to review. A regression test exercises the original counterexample.

