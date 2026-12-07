## ADDED Requirements

### Requirement: Speaker labels in the one-click chain

The system SHALL, when `POST /api/recordings/{id}/pipeline` carries `people` of 2 or more, run transcription, then speaker detection with exactly that many speakers, then the analysis labelled with that speaker run.

#### Scenario: Two people

- **GIVEN** an installed speaker model
- **WHEN** the pipeline is started with `people: 2`
- **THEN** a diarization run with min and max speakers 2 follows the transcript
- **AND** the analysis stores that diarization run id

#### Scenario: People not given

- **GIVEN** a configured pipeline
- **WHEN** it is started without `people` or with `people: 1`
- **THEN** no diarization run is created and the analysis is unlabelled

#### Scenario: Speaker model unavailable

- **GIVEN** the speaker model is not installed
- **WHEN** the pipeline is started with `people: 3`
- **THEN** the response is 409 with a hint and no job is created

#### Scenario: Speaker detection fails

- **GIVEN** a chain with `people: 2`
- **WHEN** the speaker run fails
- **THEN** no analysis is started and the transcript stays done
