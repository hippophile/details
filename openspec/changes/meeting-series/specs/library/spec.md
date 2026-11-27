## ADDED Requirements

### Requirement: Recordings can belong to a series

The system SHALL store an optional series name on each recording, editable from the Library and through `PATCH /api/recordings/{id}`, and SHALL filter the recordings list by series.

#### Scenario: Set and filter

- **GIVEN** two recordings
- **WHEN** both get series "Weekly sync" and the list is requested with `?series=weekly sync`
- **THEN** both are returned

#### Scenario: Invalid name

- **GIVEN** a recording
- **WHEN** the client sends a series of 81 characters
- **THEN** the response is 422

### Requirement: Carry-over from the previous meeting

The system SHALL return, for a recording in a series, the open to-dos and open questions of the newest done brief of the most recent earlier recording in the same series, and the Brief tab SHALL show them with links to the moment they were said.

#### Scenario: Ticked to-do is not carried

- **GIVEN** last week's recording in the series has a brief with two to-dos, one ticked done
- **WHEN** this week's carry-over is requested
- **THEN** only the unticked to-do is returned

#### Scenario: No earlier meeting

- **GIVEN** the first recording of a series
- **WHEN** its carry-over is requested
- **THEN** `previous` is null and the page shows no carry-over block
