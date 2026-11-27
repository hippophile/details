## ADDED Requirements

### Requirement: One-click transcript and Brief

The system SHALL start, from `POST /api/recordings/{id}/pipeline`, a transcription run whose job ends with a `then_analyse` step that starts a separate analysis job for that run with the configured AI model and kinds, and SHALL start nothing more when the transcription fails.

#### Scenario: Chain completes

- **GIVEN** `[pipeline]` names an installed STT model and LLM model
- **WHEN** the client POSTs the pipeline for a recording and the transcription finishes
- **THEN** an analysis group with kind `brief` exists for the new run and its job is queued

#### Scenario: Transcription fails

- **GIVEN** the STT worker dies
- **WHEN** the job ends failed
- **THEN** no analysis is created

#### Scenario: Automatic on import

- **GIVEN** `on_new = true`
- **WHEN** a file is imported in the Library
- **THEN** a pipeline run is started for it
