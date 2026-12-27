# Clinical Data Foundry
Four synthetic CSVs enter a local Python pipeline. DuckDB joins events by a stable keyed patient pseudonym. The published analytical schema omits direct identifiers, addresses, encounter IDs and free-text patient information. The API returns distinct patient counts. Source record ordinals and fixed reason codes give the operator a private audit trail without copying rejected values.

The research preset uses diabetes from any date, the earliest metformin start, age on that calendar day, and a later HbA1c strictly above 5.7 percent. Each patient's dates move by one deterministic offset. Adulthood is established before shifting to preserve birthday semantics. Date normalization uses the date written in the source, without converting to another timezone.

The original feature is a source ledger. The 1,249 repeated observation rows in our first profile motivated a check that accepted and rejected rows reconcile for each source. Input fingerprints tie every report to the files the judge supplied. A new release becomes visible only after all four sources pass the checks.

The API suppresses all counts below ten. Repeated overlapping queries could reveal a small difference between two permitted counts. A shared query ledger, restrictions on overlapping cohorts and complementary suppression across releases would be needed for a shared deployment. This local synthetic-data demonstration has no accounts or deployment dependencies. The clinical vocabulary covers the supplied extract. Unknown codes or incompatible units require review. Text observations preserve their classification; free-text results are excluded from the research store.

AI log: Codex profiled the synthetic files, proposed architectures, implemented the pipeline and interface, and prepared tests. The initial design included account management and a separate frontend service; these were removed after reviewing the brief. The first SQL build failed on an ambiguous alias; it was corrected and the full input was rerun. The independent pre-build Python and SQLite count provided a cross-check of the final SQL result.

