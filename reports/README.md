# Measurement evidence

Raw samples and environment fields are retained in the JSON files. Run commands
are documented in the repository README. Python 3.12.12 ran in Linux AMD64
containers under Docker Desktop/WSL2, with four logical CPUs visible and no
container cgroup memory limit. This was a shared desktop, not an isolated lab.

## Repeated verifier/storage runs

Measured code: `dd07e2c6ce905a831b265f5c481545e09498149d`.
Five fresh databases and seeds 41–45 per configuration, 1,000 calls per repetition.
Each synthetic call has 8–28 random actions plus boundaries, shuffled before
encoding. Timings include generation, parsing, verification, evidence/receipt/
outbox storage and commits. They exclude speech, network and output delivery.
Multiple writers include process startup. Later transcript failure handling at
`2a2a402` is outside this measured path.

| Batch | Writers | Mean calls/s | Approximate 95% Student-t interval |
|---:|---:|---:|---:|
| 1 | 1 | 280.7 | 116.9–444.5 |
| 10 | 1 | 981.9 | 692.9–1271.0 |
| 100 | 1 | 835.2 | 219.7–1450.7 |
| 1000 | 1 | 1369.7 | 1120.3–1619.1 |
| 100 | 2 | 858.2 | 647.3–1069.1 |
| 100 | 4 | 884.1 | 772.7–995.5 |

Intervals are wide and overlap. These data do not prove a reliable ranking among
the batch-100 writer configurations. More writers did not establish a clear
throughput gain. Larger batches amortize commit costs, but batch delay and
retained storage must also be considered. The chart uses categorical batch spacing.

The 10,000-call in-memory burst drained in 8.01 s;
p95 time-to-commit from the simultaneous arrival was
7.62 s. This excludes burst generation,
network and notification delivery, and does not simulate a durable queue.

## One-million-call sustained replay

Measured code: `82f0c7227301ef175d8e960b83af045cb32ae843`, default event-only path.
Batch 1,000, one writer, seed 91, one run. The later optional-context and fleet
fixes are not exercised by this workload. The run took
930.66 s, or
1074.5 calls/s, and retained
2,626,150,400 database bytes.
Audit, receipt and outbox row counts each equalled 1,000,000. Temporary storage
was removed by the benchmark after validation. This tests replay durability and
capacity; it is not a measurement of audio interpretation or live call handling.

At that synthetic row density, retaining one million calls is about 2.63 GB,
before recordings, transcripts, replicas or backups. At 100,000 calls/day that
would be roughly 0.26 GB/day for this workload. Retention and report scans become
material bottlenecks even when the mean arrival rate is only 1.16 calls/s.

## Extraction challenge

75 authored synthetic phrases and eight authored call stories. Per-event metrics
and the corpus digest are in `extraction.json`. Many event classes have 60% recall
because unfamiliar paraphrases abstain. Six unsafe stories produced four
violations and two reviews; two safe stories produced one pass and one review.
Zero unsafe passes out of six is compatible with an unsafe-pass probability up
to about 39% under a 95% Wilson interval. The set was authored alongside the
implementation and is not independent held-out evidence or real audio.

## Verification scope

The frozen runtime has 42 unit/integration tests, including a 4,681-history
default-policy oracle, 364 identity histories, 364 response histories, delivery
permutations, Unicode/byte limits, locked storage and spool replay, recovery after
commit-before-output, policy-version preferences, metadata conflicts and HTML
escaping. CI runs tests and the full offline demo natively on AMD64 and ARM64.
Bounded exhaustive tests are not a proof over all traces. Real ASR, cryptographic
producer authentication, external model calibration, real-time cross-call
enforcement and million-row HTML rendering were not validated.
