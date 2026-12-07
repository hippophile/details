## ADDED Requirements

### Requirement: Brief to-dos can be ticked

The system SHALL accept `PATCH /api/outputs/{id}/items/{idx} {"done": bool}` for `brief` outputs, updating `action_items[idx].done`, and SHALL keep answering 409 for kinds other than checklist and brief.

#### Scenario: Tick a to-do

- **GIVEN** a stored brief with two to-dos
- **WHEN** the client PATCHes item 1 with `{"done": true}`
- **THEN** the response is 200 and a reload shows to-do 1 ticked

### Requirement: Decisions can be marked right or wrong

The system SHALL accept `PATCH /api/outputs/{id}/decisions/{idx}` with `feedback` `right`, `wrong` or null on brief outputs, store it on the decision, show a wrong decision struck through on the page, and leave it out of the Markdown "Decided" section with a count line.

#### Scenario: Mark wrong

- **GIVEN** a brief with decisions d1 and d2
- **WHEN** the client marks d2 `wrong`
- **THEN** d2 is stored with `feedback: "wrong"`
- **AND** the Markdown lists only d1 under Decided and says one decision marked wrong is not shown

#### Scenario: Bad value

- **GIVEN** a brief
- **WHEN** the client sends `{"feedback": "maybe"}`
- **THEN** the response is 422
