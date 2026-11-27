## ADDED Requirements

### Requirement: Follow-up email from the Brief

The system SHALL serve `GET /api/outputs/{id}/email` for brief outputs as plain text built only from the stored brief, listing the summary, final decisions not marked wrong, to-dos not done with owner and due date, and open questions, with headings in the write-up's language, and SHALL never send email.

#### Scenario: Greek brief

- **GIVEN** a Greek brief with one final decision, one replaced decision and one open to-do without owner
- **WHEN** the email is requested
- **THEN** the text has the heading "Αποφασίστηκε" with only the final decision
- **AND** the to-do line ends with "χωρίς υπεύθυνο"

#### Scenario: Not a brief

- **GIVEN** a notes output
- **WHEN** its email is requested
- **THEN** the response is 409
