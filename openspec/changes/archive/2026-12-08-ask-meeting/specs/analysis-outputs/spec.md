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

#### Scenario: Another form of the word

- **GIVEN** a transcript that says "αποφάσεις"
- **WHEN** the user asks with "απόφαση"
- **THEN** that part of the transcript is among the excerpts sent to the model

#### Scenario: Speakers are known

- **GIVEN** a transcript run with a finished speaker run where one speaker is named "Anna"
- **WHEN** a question is asked
- **THEN** the excerpt lines carry "Anna" and quotes are still located in the transcript

#### Scenario: An answer with nothing to back it

- **GIVEN** the model answers `found: true` without a quote, twice
- **WHEN** the question is finished
- **THEN** the answer is not shown, the question is done (not failed) and the page says the model could not point to a line
