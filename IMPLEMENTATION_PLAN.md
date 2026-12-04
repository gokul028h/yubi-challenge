# Improvement milestones

Work is based on the assignment review and the supplied improvement checklist.
Each milestone must have focused automated checks and a separate commit.

1. Input and policy safety: strict schema checks, Unicode and size bounds,
   durable review records and replay history, code-aware versions, resilient CLI.
2. Reproducible execution: container and Make commands, CI, sample/failure tests.
3. Evidence pipeline: transcript baseline, uncertainty, provenance, labeled synthetic
   corpus and extraction/end-to-end evaluation. An optional model adapter must
   remain explicit about credentials, cost and unverified outputs.
4. Temporal safety: obligations, forbidden actions, deadlines, multiple effects,
   termination modes and an inline pre-action guard.
5. Cross-call controls: borrower context, persistent opt-outs, configurable local
   calling windows and daily caps. Policy examples must distinguish operational
   choices from legally verified requirements.
6. Reliability: transactional notification outbox, retries, crash recovery tests.
7. Adversarial evaluation: independent oracle, hostile transcript fixtures,
   property checks and failure-path regression tests.
8. Fleet monitoring: grouped rates, Wilson intervals, regression signals and
   deterministic stratified QA sampling.
9. Performance evidence: repeated configurations, confidence intervals, batch
   curve, million-call/burst and multiple-process writer measurements.
10. Reviewer report and final documentation: escaped static HTML evidence
    timelines, refreshed README and <=800-word submission, explicit frozen-code
    SHA and docs-only final commit convention.

Acceptance: do not claim measurements or integrations that were not executed.
Do not overwrite an already submitted frozen branch without checking its status.
