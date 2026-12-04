# Implemented improvement milestones

| Milestone | Evidence |
|---|---|
| Non-root digest-pinned container and one-command public image | Dockerfile, Makefile, native AMD64/ARM64 build/test/publish workflow |
| Input and policy safety | Exact fact/event validation, byte/ID limits, malformed input regressions |
| Durable outcomes and replay history | attempts, conservative audit snapshots, source digests and code-aware versions |
| Storage/output recovery | Lock retries, fsynced spool/replay utility, transactional outbox and recovery tests |
| Temporal rules and prevention | Shared Session/Guard, prohibitions, deadlines, counters, multiple effects, terminal waivers |
| Transcript evidence | English baseline, source turns, unknown/score abstention, adapter protocol and 75-phrase challenge |
| Borrower controls | Offline event-time audit, persistent historical opt-outs across policy changes, caps and timezone windows |
| Adversarial checking | Independent bounded oracles, delivery permutations, impersonation and malformed model output |
| Fleet statistics and reviewer UI | Wilson intervals, exploratory regression signal, stratified sampling and escaped HTML |
| Performance evidence | Repeated configurations, writer contention, burst, million-call counts, raw samples and SVG |
| Submission | Eight sections below 800 words, frozen runtime SHA and external docs-only HEAD convention |

The other agent's truncated logs were treated as proposals, not verified results.
We did not copy its Linux benchmark numbers or claim independently collected
held-out data. A provider-backed LLM/ASR adapter, cryptographic producer identity,
live cross-call enforcement, general LTL compiler and statistically controlled
production paging were not added: they require validated data, infrastructure or
operational specifications absent from this assignment. The explicit interfaces,
evaluation limits and offline demonstrations keep these boundaries reviewable.
