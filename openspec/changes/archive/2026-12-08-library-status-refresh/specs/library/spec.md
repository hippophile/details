## ADDED Requirements

### Requirement: Library shows work in progress

The system SHALL report, for each listed recording, any queued or running transcription, speaker or analysis job, and the Library SHALL show it and SHALL NOT offer "Transcribe + Brief" while it exists.

#### Scenario: Transcribing

- **GIVEN** a recording whose transcription job is running
- **WHEN** the Library loads
- **THEN** the row says it is transcribing and has no "Transcribe + Brief" button

#### Scenario: Started twice

- **GIVEN** a recording with a queued job
- **WHEN** the pipeline is posted again
- **THEN** the response is 409 and no job is added

### Requirement: Refresh keeps what the user is doing

The Library SHALL refresh rows without replacing an open audio player or an open rename field.

#### Scenario: Playing through a refresh

- **GIVEN** audio playing in one row while another recording is being processed
- **WHEN** the list refreshes
- **THEN** the same audio element keeps playing

#### Scenario: Renaming through a refresh

- **GIVEN** a half-typed new title
- **WHEN** the list refreshes
- **THEN** the field keeps the text and nothing is saved
