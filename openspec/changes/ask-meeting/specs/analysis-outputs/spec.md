## ADDED Requirements

### Requirement: Ask a question about one recording

The system SHALL answer a question about a transcript run by retrieving the best-matching transcript windows with BM25 over normalised tokens, asking the chosen model to answer only from those excerpts with verbatim quotes, and storing the question, answer and located quotes.

#### Scenario: Answer with a moment

- **GIVEN** a transcript where "ship on Friday" is said at 32:00
- **WHEN** the user asks "when do we ship?"
- **THEN** the answer has a found quote located at 32:00 and the page shows it as ▶ 32:00

#### Scenario: Not in the recording

- **GIVEN** a transcript that never mentions a budget
- **WHEN** the user asks about the budget and the model returns `found: false`
- **THEN** the page shows "Not found in this recording."
