## ADDED Requirements

### Requirement: Quote support check on request

The system SHALL, when asked for an analysis group, ask a model in batches whether each found quote supports its item, store `support` with verdict `supports`, `partly`, `no` or `unchecked` and a short reason on each item, and show the verdict next to the quote.

#### Scenario: Contradicting quote

- **GIVEN** a notes bullet "the release moved to Friday whose quote says it stays on Monday
- **WHEN** the support check runs and the model answers `no`
- **THEN** the item is stored with `support.verdict` `no` and shown greyed with ✕

#### Scenario: Missing pair

- **GIVEN** a batch of 15 pairs
- **WHEN** the reply covers only 14
- **THEN** the 15th item is stored `unchecked`
